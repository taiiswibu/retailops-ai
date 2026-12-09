// Read-only product acceptance. Authentication may create a staff session; no business writes.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const before = process.argv.includes('--before'), stage = before ? 'before' : 'after';
const base = 'http://127.0.0.1:4180', root = 'output/catalog-standardization', out = `${root}/browser-${stage}`;
fs.mkdirSync(out, { recursive: true });
const baseline = JSON.parse(fs.readFileSync(`${root}/public-before.json`, 'utf8'));
const plan = JSON.parse(fs.readFileSync(`${root}/plan.json`, 'utf8'));
const expected = new Map(baseline.map(row => [row.id, { ...row }]));
if (!before) for (const proposal of plan.proposals) Object.assign(expected.get(proposal.id), proposal.changes);
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'vi-VN', timezoneId: 'Asia/Ho_Chi_Minh' });
const page = await context.newPage(); page.setDefaultTimeout(15000);
const checks = [], errors = [], writes = [], expected401 = [];
page.on('pageerror', error => errors.push(error.name));
page.on('request', request => {
  if (request.url().startsWith(base + '/api/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) writes.push(new URL(request.url()).pathname);
});
page.on('response', response => {
  if (!response.url().startsWith(base + '/api/')) return;
  const route = new URL(response.url()).pathname;
  if (response.status() === 401 && route === '/api/v1/store/staff/session') expected401.push(route);
  else if (response.status() >= 400) errors.push(`HTTP${response.status()} ${route}`);
});
async function check(name, action) {
  try { await action(); checks.push({ name, status: 'PASS' }); }
  catch (error) { checks.push({ name, status: 'FAIL', reason: error.name, detail: error.name === 'AssertionError' ? error.message.split('\n')[0].slice(0, 180) : 'Browser step did not complete' }); }
}
async function go(route) {
  const url = base + '/#/' + route;
  if (page.url() === url) await page.reload(); else await page.goto(url);
}
async function fits() { assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Viewport overflow'); }
async function capture(name) {
  const dialog = await page.locator('dialog[open]').count();
  await page.evaluate(async () => {
    window.scrollTo(0, 0); document.querySelector('dialog[open]')?.scrollTo(0, 0);
    await Promise.all(Array.from(document.images).filter(image => image.getBoundingClientRect().top < innerHeight)
      .map(image => image.complete ? Promise.resolve() : new Promise(resolve => {
        image.addEventListener('load', resolve, { once: true }); image.addEventListener('error', resolve, { once: true }); setTimeout(resolve, 6000);
      })));
  });
  await page.screenshot({ path: `${out}/${name}.png`, animations: 'disabled', maskColor: '#e2e8e4',
    mask: dialog ? [] : [page.locator('.admin-user')] });
}
try {
  const status = await (await context.request.get(base + '/api/v1/store/status')).json();
  assert.equal(status.environment, 'DEMO'); assert.equal(status.database, 'retailops_demo');
  assert.equal(status.revision, execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8', windowsHide: true }).trim());
  const products = [];
  for (let offset = 0; offset < 1000; offset += 100) {
    const response = await context.request.get(`${base}/api/v1/store/products?limit=100&offset=${offset}`); assert.equal(response.status(), 200);
    const data = await response.json(); products.push(...data.items); if (!data.has_more) break;
  }
  await check('published-snapshot-and-money-stock-identity-invariants', async () => {
    assert.equal(products.length, baseline.length); assert.equal(new Set(products.map(row => row.barcode)).size, products.length);
    assert.equal(products.filter(row => row.can_order).length, baseline.filter(row => row.can_order).length);
    for (const product of products) {
      const old = baseline.find(row => row.id === product.id); assert(old);
      for (const key of ['sku', 'barcode', 'name', 'sale_vnd', 'available', 'stock_unit', 'can_order', 'observed_at'])
        assert(product[key] === old[key], `Immutable/operational field changed: ${key}`);
      for (const key of ['name_vi', 'brand', 'category', 'package', 'image_url'])
        assert(product[key] === expected.get(product.id)[key], `Published metadata differs from reviewed plan: ${product.barcode} ${key}`);
    }
  });
  for (const product of products.filter(row => row.can_order)) await check(`buyable-product-${product.barcode}`, async () => {
    await go(`store/products/${product.id}`); await page.getByRole('heading', { name: product.name_vi || product.name, exact: true }).waitFor();
    const image = page.locator('.retail-photo img'); await image.waitFor();
    await page.waitForFunction(() => Array.from(document.querySelectorAll('.retail-photo img')).some(image => image.complete && image.naturalWidth > 0));
    if (product.package) assert((await page.locator('.retail-detail').innerText()).includes(product.package));
    await page.locator('.retail-extra summary').click();
    assert((await page.locator('.retail-extra').innerText()).includes(product.barcode));
    assert.match(await page.locator('.retail-test-banner').innerText(), /DEMO.*Không thu tiền/);
    if (['19345888', '8934588843051', '8934588063053', '8934673101097'].includes(product.barcode)) await capture(`product-${product.barcode}`);
  });
  for (const width of [1440, 320, 390, 414, 480]) await check(`store-search-responsive-${width}`, async () => {
    await page.setViewportSize({ width, height: width === 1440 ? 1000 : 896 }); await go('store');
    await page.locator('.retail-card').first().waitFor(); await fits(); await capture(`store-${width}`);
    await page.getByRole('textbox', { name: 'Sản phẩm', exact: true }).fill('8934588843051');
    await page.getByRole('button', { name: 'Tìm kiếm', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('.retail-card').length === 1);
    const item = products.find(row => row.barcode === '8934588843051');
    assert.equal(await page.locator('.retail-card > a').getAttribute('href'), `#/store/products/${item.id}`);
    await fits(); await capture(`search-${width}`);
  });
  await page.setViewportSize({ width: 1440, height: 1000 }); await go('admin');
  const credential = process.env.QA_STAFF_CREDENTIAL; assert(credential && path.isAbsolute(credential));
  const password = execFileSync('pwsh.exe', ['-NoProfile', '-Command', '(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'], { encoding: 'utf8', windowsHide: true }).trim();
  await page.locator('[name=username]').fill('demo-admin'); await page.locator('[name=password]').fill(password);
  await page.getByRole('button', { name: 'Vào quản trị', exact: true }).click(); await page.locator('.admin-shell').waitFor();
  if (process.argv.includes('--deployed')) await check('deployed-targeted-queue-replays-without-new-job', async () => {
    const selection = JSON.parse(fs.readFileSync(`${root}/priority-selection.json`, 'utf8'));
    const run = JSON.parse(fs.readFileSync(`${root}/priority-run.json`, 'utf8'));
    const response = await context.request.post(base + '/api/v1/store/staff/collection/runs', {
      headers: { 'X-RetailOps-Action': 'store' },
      data: { source: 'off', barcodes: selection.barcodes, key: selection.request_key },
    });
    assert.equal(response.status(), 202, `Replay HTTP ${response.status()}`);
    const replay = await response.json(); assert.equal(replay.id, run.id); assert.equal(replay.replayed, true);
  });
  await check('admin-current-published-revision-and-original-source', async () => {
    const response = await context.request.get(base + '/api/v1/store/staff/products?limit=100&offset=0'); assert.equal(response.status(), 200);
    const first = await response.json(); const items = [...first.items];
    if (first.has_more) items.push(...(await (await context.request.get(base + '/api/v1/store/staff/products?limit=100&offset=100')).json()).items);
    for (const proposal of plan.proposals) {
      const product = items.find(row => row.id === proposal.id); assert(product);
      assert.equal(product.current_version, proposal.base_version + 1);
      assert.equal(product.published_version, before ? proposal.base_version : proposal.base_version + 1);
    }
    await go('admin/catalog'); await page.getByRole('button', { name: 'Chi tiết', exact: true }).first().waitFor();
    await page.getByRole('button', { name: 'Chi tiết', exact: true }).first().click();
    const dialog = page.getByRole('dialog'); await dialog.locator('[name=evidence]').waitFor();
    assert(await dialog.locator('[name=evidence]').getAttribute('required') !== null);
    await capture('admin-revision-detail'); await page.keyboard.press('Escape');
  });
  await check('no-new-runtime-errors-or-business-writes', async () => {
    assert.deepEqual(errors, []); assert(writes.every(route => route === '/api/v1/store/staff/login'));
  });
  const result = { stage, revision: status.revision, planDigest: plan.digest, checks, errors, expected401,
    businessWrites: writes.filter(route => route !== '/api/v1/store/staff/login'), products: products.length,
    buyable: products.filter(row => row.can_order).length,
    limitations: ['Local Edge; no real iOS or screenreader', 'Product labels are community-source corroboration, not manufacturer certification', 'No cart order, payment, publish, approval, LLM or workflow action by browser'] };
  fs.writeFileSync(`${out}/results.json`, JSON.stringify(result, null, 2));
  console.log(JSON.stringify({ stage, revision: status.revision, pass: checks.filter(check => check.status === 'PASS').length, fail: checks.filter(check => check.status === 'FAIL'), errors, businessWrites: result.businessWrites }));
  if (checks.some(check => check.status === 'FAIL')) process.exitCode = 1;
} finally { await browser.close(); }
