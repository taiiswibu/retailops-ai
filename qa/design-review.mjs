// Targeted acceptance for the seven accepted design findings. No business writes.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';

const stage = process.argv.includes('--before') ? 'before' : 'after';
const base = 'http://127.0.0.1:4180';
const out = `output/design-review/final/${stage}`;
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'vi-VN', timezoneId: 'Pacific/Honolulu', permissions: ['clipboard-read', 'clipboard-write'] });
const page = await context.newPage();
page.setDefaultTimeout(12000);
const checks = [], errors = [], writes = [], expected401 = [], measurements = [];
page.on('pageerror', error => errors.push(error.name));
page.on('response', response => {
  if (!response.url().startsWith(base + '/api/')) return;
  const route = new URL(response.url()).pathname;
  if (response.status() === 401 && ['/api/v1/store/staff/session', '/api/v1/store/staff/order-management'].includes(route)) expected401.push(route);
  else if (response.status() >= 400) errors.push(`HTTP${response.status()} ${route}`);
});
page.on('request', request => {
  if (request.url().startsWith(base + '/api/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) writes.push(new URL(request.url()).pathname);
});
async function check(name, work) {
  try { await work(); checks.push({ name, status: 'PASS' }); }
  catch (error) { checks.push({ name, status: 'FAIL', reason: error.name, detail: error.name === 'AssertionError' ? error.message.slice(0, 220) : 'Browser step did not complete' }); }
}
async function go(route) {
  const url = `${base}/#/${route}`;
  if (page.url() === url) await page.reload(); else await page.goto(url);
}
async function viewport(width) { await page.setViewportSize({ width, height: width === 1440 ? 1000 : 896 }); }
async function fits() { assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Page overflows'); }
async function capture(name, order = false) {
  const dialog = page.locator('dialog[open]');
  const open = await dialog.count();
  await page.evaluate(async () => {
    window.scrollTo(0, 0); document.querySelector('dialog[open]')?.scrollTo(0, 0);
    await Promise.all(Array.from(document.images).filter(image => image.getBoundingClientRect().top < innerHeight)
      .map(image => image.complete ? Promise.resolve() : new Promise(resolve => {
        image.addEventListener('load', resolve, { once: true }); image.addEventListener('error', resolve, { once: true }); setTimeout(resolve, 5000);
      })));
  });
  await page.screenshot({ path: `${out}/${name}.png`, animations: 'disabled', maskColor: '#e2e8e4', mask: [
    ...(!open ? [page.locator('.admin-user')] : []),
    ...(order ? [dialog.locator('p').filter({ hasText: /^(Nhận tại cửa hàng|Giao đến địa chỉ)/ })] : []),
  ] });
}
try {
  const runtime = await (await context.request.get(base + '/api/v1/store/status')).json();
  assert.equal(runtime.environment, 'DEMO'); assert.equal(runtime.database, 'retailops_demo');
  const revision = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8', windowsHide: true }).trim();
  assert.equal(runtime.revision, revision);
  const catalog = [];
  for (let offset = 0; offset < 1000; offset += 100) {
    const response = await context.request.get(`${base}/api/v1/store/products?limit=100&offset=${offset}`);
    assert.equal(response.status(), 200);
    const data = await response.json(); catalog.push(...data.items); if (!data.has_more) break;
  }
  const digest = createHash('sha256').update(JSON.stringify(catalog.map(({ id, sku, name, name_vi, brand, category, package: pack, image_url, sale_vnd, available, stock_unit, version }) =>
    ({ id, sku, name, name_vi, brand, category, package: pack, image_url, sale_vnd, available, stock_unit, version })).sort((a, b) => a.id.localeCompare(b.id)))).digest('hex');
  await check('F5-store-copy-and-demo-disclosure', async () => {
    await go('store'); await page.locator('.retail-card').first().waitFor();
    const banner = await page.locator('.retail-test-banner').innerText();
    assert.match(banner, /DEMO/); assert.match(banner, /Giá\/tồn và đơn mô phỏng/); assert.match(banner, /Không thu tiền/);
    assert(!banner.includes('Telegram')); assert(!(await page.locator('.retail-hero').innerText()).includes('hiển thị trước'));
  });
  await check('F7-empty-clears-query-category-brand-and-offset', async () => {
    await go('store'); await page.locator('.retail-card').first().waitFor();
    const firstId = await page.locator('.retail-card > a').first().getAttribute('href');
    await page.getByRole('button', { name: 'Trang sau', exact: true }).click();
    await page.getByRole('button', { name: 'Trang trước', exact: true }).waitFor();
    await page.getByRole('textbox', { name: 'Sản phẩm', exact: true }).fill('NO_MATCH_DESIGN_REVIEW');
    await page.locator('[name=category]').selectOption({ index: 1 }); await page.locator('[name=brand]').selectOption({ index: 1 });
    await page.getByRole('button', { name: 'Tìm kiếm', exact: true }).click();
    await page.getByText('Chưa có dữ liệu sản phẩm phù hợp.', { exact: true }).or(page.getByRole('heading', { name: 'Không tìm thấy sản phẩm', exact: true })).waitFor();
    await capture('F7-empty-1440');
    assert.equal(await page.getByRole('button', { name: 'Xóa bộ lọc', exact: true }).count(), 1, 'Empty state has no filter reset action');
    const reloadRequest = page.waitForRequest(request => request.url().includes('/api/v1/store/products?') && new URL(request.url()).searchParams.get('q') === '' && new URL(request.url()).searchParams.get('offset') === '0');
    // Avoid an unhandled waiter if baseline has no reset button.
    reloadRequest.catch(() => {});
    await page.getByRole('button', { name: 'Xóa bộ lọc', exact: true }).click();
    const request = await reloadRequest; const params = new URL(request.url()).searchParams;
    assert(!params.get('category')); assert(!params.get('brand'));
    await page.locator('.retail-card').first().waitFor();
    assert.equal(await page.locator('[name=q]').inputValue(), ''); assert.equal(await page.locator('[name=category]').inputValue(), ''); assert.equal(await page.locator('[name=brand]').inputValue(), '');
    assert.equal(await page.locator('.retail-card > a').first().getAttribute('href'), firstId);
    assert.equal(await page.getByRole('button', { name: 'Trang trước', exact: true }).count(), 0);
    assert.equal(await page.locator('[name=q]').evaluate(el => el === document.activeElement), true);
  });
  for (const width of [1440, 320, 390, 414, 480]) await check(`store-and-empty-${width}`, async () => {
    await viewport(width); await go('store'); await page.locator('.retail-card').first().waitFor(); await fits(); await capture(`store-${width}`);
    await page.locator('[name=q]').fill('NO_MATCH_DESIGN_REVIEW'); await page.getByRole('button', { name: 'Tìm kiếm', exact: true }).click();
    await page.getByText('Chưa có dữ liệu sản phẩm phù hợp.', { exact: true }).or(page.getByRole('heading', { name: 'Không tìm thấy sản phẩm', exact: true })).waitFor(); await fits(); await capture(`F7-empty-${width}`);
  });
  await viewport(1440); await go('admin');
  const credential = process.env.QA_STAFF_CREDENTIAL;
  assert(credential && path.isAbsolute(credential));
  const password = execFileSync('pwsh.exe', ['-NoProfile', '-Command', '(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'], { encoding: 'utf8', windowsHide: true }).trim();
  await page.locator('[name=username]').fill('demo-admin'); await page.locator('[name=password]').fill(password);
  await page.getByRole('button', { name: 'Vào quản trị', exact: true }).click(); await page.locator('.admin-shell').waitFor();
  await check('F1-run-success-and-actual-report-link', async () => {
    await go('admin/agents'); await page.locator('.admin-agent-grid .panel').first().waitFor(); await capture('F1-agents-1440');
    const response = await context.request.get(base + '/api/v1/store/staff/agents'); assert.equal(response.status(), 200); const agents = await response.json();
    for (const agent of agents) if (agent.latest?.state === 'succeeded') {
      const card = page.locator('.admin-agent-grid .panel').filter({ has: page.getByRole('heading', { name: agent.name, exact: true }) });
      assert(await card.getByText('Lượt chạy hoàn tất', { exact: true }).count());
      if (agent.latest.report_id) assert.equal(await card.getByRole('link', { name: 'Mở kết quả báo cáo', exact: true }).getAttribute('href'), `#/admin/approvals?report=${encodeURIComponent(agent.latest.report_id)}`);
    }
    const withReport = agents.find(agent => agent.latest?.report_id); assert(withReport, 'No existing report available for read-only link verification');
    const reportId = withReport.latest.report_id;
    const readReport = page.waitForResponse(response => response.url().endsWith('/staff/reports/' + reportId));
    await page.locator('.admin-agent-grid .panel').filter({ has: page.getByRole('heading', { name: withReport.name, exact: true }) }).getByRole('link', { name: 'Mở kết quả báo cáo', exact: true }).click();
    const reportResponse = await readReport; assert.equal(reportResponse.status(), 200);
    const report = await reportResponse.json();
    await page.locator('.report-result-heading + .admin-report').waitFor();
    assert((await page.locator('.report-result-heading + .admin-report').innerText()) === report.content, 'Selected report content differs from API');
    assert.equal(new URLSearchParams(page.url().split('?')[1]).get('report'), reportId);
    assert(await page.locator('.report-result-heading').evaluate(el => el === document.activeElement));
    assert.match(await page.locator('main').innerText(), /Telegram.*mô phỏng/);
  });
  for (const width of [1440, 320, 390, 414, 480]) await check(`F3-catalog-fields-${width}`, async () => {
    await viewport(width); await go('admin/catalog'); const trigger = page.getByRole('button', { name: 'Chi tiết', exact: true }).first(); await trigger.click();
    const dialog = page.getByRole('dialog'); await dialog.locator('[name=evidence]').waitFor(); await fits();
    const form = dialog.locator('form').first();
    const controlWidths = await form.locator('[name=name], [name=name_vi], [name=category_id], [name=source_id], [type=url]').evaluateAll(elements => elements.map(el => Math.round(el.getBoundingClientRect().width)));
    measurements.push({ name: 'catalog-field-widths', width, values: controlWidths });
    await capture(`F3-catalog-${width}`);
    if (width <= 480) assert(controlWidths.every(value => value >= width - 75), 'Mobile evidence controls still split into narrow columns');
    assert(await form.locator('[name=name]').getAttribute('required') !== null);
    assert(await dialog.locator('[name=evidence]').getAttribute('required') !== null);
    assert.equal(await dialog.locator('[name=operation] option[value=publish]').count(), 1);
    assert.equal(await dialog.evaluate(el => el.contains(document.activeElement)), true);
    if (stage !== 'before') {
      const disclosure = form.locator('.catalog-url-field details').first(); await disclosure.locator('summary').click();
      assert.equal(await disclosure.locator('p').innerText(), await form.locator('[type=url]').first().inputValue()); await fits();
    }
    await page.keyboard.press('Escape'); assert(await trigger.evaluate(el => el === document.activeElement));
  });
  for (const width of [1440, 320, 390, 414, 480]) await check(`F2-tabs-keyboard-${width}`, async () => {
    await viewport(width); await go('admin/design-system'); const tabs = page.getByRole('tab'); await tabs.first().waitFor(); await tabs.first().click();
    await capture(`F2-tabs-${width}`);
    const tops = await tabs.evaluateAll(elements => elements.map(el => Math.round(el.getBoundingClientRect().top))); assert.equal(new Set(tops).size, 1, 'Tabs wrap across rows');
    await tabs.first().focus();
    for (const [key, index] of [['ArrowRight', 1], ['End', 2], ['Home', 0], ['ArrowLeft', 2]]) {
      await page.keyboard.press(key); assert.equal(await tabs.nth(index).getAttribute('aria-selected'), 'true');
      assert(await tabs.nth(index).evaluate(el => {
        const r = el.getBoundingClientRect(), p = el.parentElement.getBoundingClientRect(); return el === document.activeElement && r.left >= p.left - 1 && r.right <= p.right + 1;
      }), 'Focused tab is clipped');
    }
    await fits(); await capture(`F2-tabs-${width}`);
  });
  await check('F4-native-date-hint-and-date-only-roundtrip', async () => {
    await go('admin/agents'); const date = page.getByLabel('Báo cáo từ ngày', { exact: true }); await date.waitFor();
    assert.equal(await date.getAttribute('type'), 'date');
    const description = await date.getAttribute('aria-describedby'); assert(description);
    assert.match(await page.locator(`[id="${description}"]`).innerText(), /trình duyệt/);
    await date.fill('2026-12-09'); assert.equal(await date.inputValue(), '2026-12-09'); await date.fill('');
    measurements.push({ name: 'native-date-environment', locale: await page.evaluate(() => navigator.language), lang: await page.locator('html').getAttribute('lang'), timezone: 'Pacific/Honolulu', valueRoundTrip: '2026-12-09' });
    await capture('F4-date-hint');
  });
  for (const width of [1440, 320, 390, 414, 480]) await check(`F6-full-order-id-and-copy-${width}`, async () => {
    await viewport(width); await go('admin/orders'); const trigger = page.getByRole('button', { name: 'Chi tiết / xử lý', exact: true }).first(); await trigger.click();
    const dialog = page.getByRole('dialog'); await dialog.locator('h3').first().waitFor();
    await capture(`F6-order-${width}`, true);
    assert.equal(await dialog.getByRole('heading', { name: 'Chi tiết đơn hàng', exact: true }).count(), 1, 'Order UUID still embedded in heading');
    const id = await dialog.locator('.ds-business-id code').innerText(); assert.match(id, /^[0-9a-f-]{36}$/i);
    await dialog.getByRole('button', { name: 'Sao chép mã đơn', exact: true }).click();
    await dialog.getByRole('status').filter({ hasText: 'Đã sao chép mã đơn đầy đủ' }).waitFor(); assert.equal(await page.evaluate(() => navigator.clipboard.readText()), id);
    assert.equal(await dialog.locator('summary').filter({ hasText: 'Lịch sử và mã đầy đủ' }).count(), 1);
    await fits(); await capture(`F6-order-${width}`, true); await page.keyboard.press('Escape'); assert(await trigger.evaluate(el => el === document.activeElement));
  });
  if (stage !== 'before') await check('F6-clipboard-denial-offers-honest-recovery', async () => {
    const denied = await browser.newContext({ viewport: { width: 390, height: 896 }, locale: 'en-US', timezoneId: 'Asia/Ho_Chi_Minh' });
    await denied.addInitScript(() => { Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => { throw new DOMException('Denied', 'NotAllowedError'); } } }); });
    const deniedPage = await denied.newPage();
    try {
      await deniedPage.goto(base + '/#/admin'); await deniedPage.locator('[name=username]').fill('demo-admin'); await deniedPage.locator('[name=password]').fill(password);
      await deniedPage.getByRole('button', { name: 'Vào quản trị', exact: true }).click(); await deniedPage.locator('.admin-shell').waitFor();
      await deniedPage.goto(base + '/#/admin/orders'); await deniedPage.getByRole('button', { name: 'Chi tiết / xử lý', exact: true }).first().click();
      await deniedPage.getByRole('button', { name: 'Sao chép mã đơn', exact: true }).click();
      await deniedPage.getByRole('status').filter({ hasText: 'Chưa sao chép được' }).waitFor();
      assert.equal(await deniedPage.getByRole('status').filter({ hasText: 'Đã sao chép mã đơn đầy đủ' }).count(), 0);
      await deniedPage.goto(base + '/#/admin/agents');
      const date = deniedPage.getByLabel('Báo cáo từ ngày', { exact: true }); await date.fill('2026-12-09');
      assert.equal(await date.inputValue(), '2026-12-09'); assert(await date.getAttribute('aria-describedby'));
      measurements.push({ name: 'native-date-environment', locale: await deniedPage.evaluate(() => navigator.language), timezone: 'Asia/Ho_Chi_Minh', valueRoundTrip: '2026-12-09' });
    } finally { await denied.close(); }
  });
  await check('no-unexpected-errors-or-business-writes', async () => {
    assert.deepEqual(errors, []); assert(writes.every(route => route === '/api/v1/store/staff/login'));
  });
  const results = { stage, revision, checks, measurements, errors, expected401, businessWrites: writes.filter(route => route !== '/api/v1/store/staff/login'), catalog: { count: catalog.length, sha256: digest }, limitations: ['Local Edge; not real iOS, screenreader or WCAG certification', 'No business mutation, LLM, approval or workflow action', 'Clipboard denial is explicitly injected UI failure'] };
  fs.writeFileSync(`${out}/results.json`, JSON.stringify(results, null, 2));
  console.log(JSON.stringify({ stage, revision, pass: checks.filter(check => check.status === 'PASS').length, fail: checks.filter(check => check.status === 'FAIL'), errors, businessWrites: results.businessWrites }));
  if (stage !== 'before' && checks.some(check => check.status === 'FAIL')) process.exitCode = 1;
} finally { await browser.close(); }
