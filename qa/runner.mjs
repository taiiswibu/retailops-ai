import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const suite = process.env.QA_SUITE || 'read_only';
const fixture = suite === 'fixture';
const base = fixture ? 'http://127.0.0.1:4181' : 'http://127.0.0.1:4173';
const runId = process.env.QA_RUN_ID;
assert.match(runId || '', /^[a-f0-9-]{36}$/);
assert(['read_only', 'fixture'].includes(suite));
const out = path.resolve(process.env.QA_OUTPUT);
fs.mkdirSync(out, { recursive: true });
const result = {run_id: runId, suite, environment: fixture ? 'TEST' : 'LIVE',
  revision: process.env.QA_REVISION || null, simulated: false, checks: [], logs: [],
  limitations: ['Fixed regression scenarios; not a complete security or accessibility audit.',
    'Read-only suite writes only login sessions and chatbot telemetry; no orders or business changes.']};
const block = code => { const e = new Error(code); e.blocked = true; throw e; };
let browser, page, context;
let current = 'setup';
const cleanPath = value => {try {return new URL(value).pathname;} catch {return '/';}};
async function check(name, steps, fn) {
  current = name;
  const entry = {name, steps, url: base, status: 'PASS'};
  const start = Date.now();
  try {await fn();}
  catch (e) {entry.status = e.blocked ? 'BLOCKED' : 'FAIL'; entry.code = e.blocked ? e.message : e.name === 'TimeoutError' ? 'browser_step_timeout' : 'assertion_failed';
    if(e.name === 'AssertionError' && ['string','number','boolean'].includes(typeof e.actual) && ['string','number','boolean'].includes(typeof e.expected))
      entry.comparison = {actual:String(e.actual).slice(0,40),expected:String(e.expected).slice(0,40)};}
  entry.duration_ms = Date.now() - start;
  if (page && (process.env.QA_CAPTURE !== 'failures' || entry.status === 'FAIL')) {
    entry.url = page.url().startsWith(base) ? page.url().split('?')[0] : base;
    const filename = name + '.png';
    // Do not capture passwords, customer tables, chat messages or user identity.
    try {await page.screenshot({path: path.join(out, filename), fullPage: false,
      mask: [page.locator('input, textarea, table, .shopping-messages, .admin-user, .retail-rows')]});
      entry.screenshot = `/api/v1/store/staff/quality/artifacts/${runId}/${filename}`;
    } catch {entry.screenshot_unavailable = true;}
  }
  result.checks.push(entry);
}

try {
  browser = await chromium.launch({channel: 'msedge', headless: true});
  context = await browser.newContext({viewport: {width: 1440, height: 1000},
    extraHTTPHeaders: {'X-RetailOps-Action': 'store'}});
  context.setDefaultTimeout(12000);
  // All mutations are denied except explicit authentication/chat or the isolated TEST suite.
  await context.route('**/api/v1/store/**', async route => {
    const req = route.request();
    const pathname = cleanPath(req.url());
    if (!['GET', 'HEAD'].includes(req.method()) && !fixture &&
      !['/api/v1/store/staff/login', '/api/v1/store/staff/logout', '/api/v1/store/support'].includes(pathname)) {
      result.logs.push({kind:'mutation_denied', path:pathname, check:current});
      return route.abort('blockedbyclient');
    }
    return route.continue();
  });
  page = await context.newPage();
  page.on('pageerror', () => result.logs.push({kind:'pageerror',check:current,code:'uncaught_javascript'}));
  page.on('console', msg => {if(msg.type() === 'error' && !/\b401\b.*Unauthorized/.test(msg.text())) result.logs.push({kind:'console_error',check:current,code:'browser_console_error'});});
  page.on('response', r => {if(r.url().startsWith(base) && r.status() >= 500)
    result.logs.push({kind:'http_error',check:current,path:cleanPath(r.url()),status:r.status()});});
  page.on('requestfailed', r => {if(r.url().startsWith(base) && r.failure()?.errorText !== 'net::ERR_ABORTED')
    result.logs.push({kind:'network_error',check:current,path:cleanPath(r.url())});});
  let products, selected, staff = false;
  await check('api-health', ['GET health and environment', 'Verify LIVE or isolated TEST identity'], async () => {
    if(fixture && process.env.QA_FIXTURE_ENABLED !== '1') block('fixture_not_enabled');
    const s = await context.request.get(base + '/api/v1/store/status');
    assert.equal(s.status(), 200);
    const mode = await s.json();
    assert(fixture ? mode.test_environment : mode.environment === 'LIVE' && mode.operating && !mode.demo && !mode.test_environment);
    assert.equal((await context.request.get(base + '/api/v1/health')).status(), 200);
  });
  if(result.checks[0].status !== 'PASS') block('environment_identity_failed');
  const faultFile = path.resolve('output/playwright/quality-fixture/fault.json');
  if(fixture && fs.existsSync(faultFile) && JSON.parse(fs.readFileSync(faultFile)).catalog_503 === true) {
    result.simulated = true;
    await context.route('**/api/v1/store/products?*', route => route.fulfill({status:503,contentType:'application/json',
      body:JSON.stringify({detail:'TEST controlled catalog failure'})}));
  }
  await check('storefront-search', ['Open storefront', 'Search known catalog SKU', 'Verify rendered product link'], async () => {
    const response = await context.request.get(base + '/api/v1/store/products?limit=100');
    assert.equal(response.status(), 200); products = (await response.json()).items;
    selected = products.find(p => p.can_order && (!fixture || p.sku.startsWith('TEST-')))
      || (!fixture && (products.find(p => p.sale_vnd !== null) || products[0]));
    if(!selected) block('catalog_empty');
    await page.goto(base + '/#/store');
    await page.locator('[name=q]').fill(selected.sku);
    await page.getByRole('button',{name:'Tìm kiếm',exact:true}).click();
    await page.locator(`a[href="#/store/products/${selected.id}"]`).first().waitFor();
  });
  await check('product-cart', ['Open product detail', 'Add one unit to browser cart', 'Verify current total and quantity'], async () => {
    if(!selected) block('catalog_required');
    await page.goto(base + '/#/store/products/' + selected.id);
    if(!selected.can_order) {
      assert.equal(await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).isEnabled(), false);
      return;
    }
    await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).click();
    await page.goto(base + '/#/store/cart');
    await page.getByRole('heading',{name:'Giỏ hàng',exact:true}).waitFor();
    assert.equal(await page.locator('.retail-cart-line').count(), 1);
    assert.match(await page.locator('.retail-cart-line').innerText(), new RegExp(String(selected.sale_vnd / 1000)));
  });
  await check('login-permissions', ['Guest reads staff API: 401', 'Staff logs in via form', 'Staff session has admin/manager role'], async () => {
    assert.equal((await context.request.get(base + '/api/v1/store/staff/summary')).status(), 401);
    await page.goto(base + '/#/admin/agents');
    let username = 'admin', password = 'staff-fixture-password';
    if(!fixture) {
      const credential = process.env.QA_STAFF_CREDENTIAL;
      if(!credential || !fs.existsSync(credential)) block('staff_credential_unavailable');
      // Fixed command, credential path via environment. Never interpolate a secret or path in shell source.
      // Windows PowerShell is available on the Windows host; no pwsh installation required.
      // Read only the locally encrypted PSCredential. Capture stdout privately, never log it.
      try {
        const ps = path.join(process.env.SYSTEMROOT || 'C:\\Windows', 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
        const raw = execFileSync(ps,['-NoProfile','-NonInteractive','-Command',
          '[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $ErrorActionPreference = "Stop"; $c = Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL; if ($c -isnot [System.Management.Automation.PSCredential]) { throw "Invalid credential" }; @{username=$c.UserName; password=$c.GetNetworkCredential().Password} | ConvertTo-Json -Compress'],
          {encoding:'utf8',windowsHide:true,stdio:['ignore','pipe','pipe'],timeout:10000,maxBuffer:16384});
        const local = JSON.parse(raw);
        if(typeof local.username !== 'string' || !local.username || typeof local.password !== 'string' || !local.password) throw new Error('Invalid credential');
        username = local.username; password = local.password;
      } catch {
        block('staff_credential_unreadable');
      }
    }
    await page.locator('[name=username]').fill(username);
    await page.locator('[name=password]').fill(password);
    await page.getByRole('button',{name:'Vào quản trị',exact:true}).click();
    await page.getByRole('heading',{name:'Agent Center',exact:true}).waitFor();
    const response = await context.request.get(base + '/api/v1/store/staff/session');
    assert.equal(response.status(), 200); assert(['admin','manager'].includes((await response.json()).role)); staff = true;
  });
  await check('admin-dashboard-orders', ['Open dashboard', 'Read operational overview', 'Open order queue'], async () => {
    if(!staff) block('staff_login_required');
    await page.goto(base + '/#/admin/dashboard');
    assert.equal((await context.request.get(base + '/api/v1/store/staff/bi')).status(), 200);
    await page.goto(base + '/#/admin/orders');
    await page.getByRole('heading',{name:'Đơn hàng',exact:true}).waitFor();
    assert.equal((await context.request.get(base + '/api/v1/store/staff/records/orders')).status(), 200);
  });
  await check('agent-approval-center', ['Read Agent Center', 'Open Approval Center', 'Verify readable reports'], async () => {
    if(!staff) block('staff_login_required');
    await page.goto(base + '/#/admin/agents');
    await page.getByRole('heading',{name:'Agent Center',exact:true}).waitFor();
    await page.getByRole('link',{name:'Mở Approval Center',exact:true}).click();
    await page.getByRole('heading',{name:'Báo cáo cần quyết định',exact:true}).waitFor();
  });
  await check('chatbot', ['Open floating chatbot', 'Ask COD policy (deterministic local path)', 'Verify answer and sources'], async () => {
    await page.goto(base + '/#/store');
    await page.getByRole('button',{name:'Hỏi trợ lý',exact:false}).click();
    await page.locator('[name=question]').fill('Thanh toán COD như thế nào?');
    const response = page.waitForResponse(r => cleanPath(r.url()) === '/api/v1/store/support' && r.request().method() === 'POST');
    await page.getByRole('button',{name:'Gửi',exact:true}).click();
    const r = await response; assert.equal(r.status(), 200); assert.equal((await r.json()).mode, 'local');
    await page.locator('.shopping-answer').waitFor();
  });
  await check('checkout-cod', ['Verify test identity and TEST SKU', 'Customer logs in', 'Place one COD pickup order', 'Verify unpaid order and guest isolation'], async () => {
    if(!fixture) block('requires_isolated_test_fixture');
    if(!selected?.sku.startsWith('TEST-')) block('requires_test_sku');
    await page.goto(base + '/#/store/account');
    await page.locator('[name=email]').fill('qa-test@example.invalid');
    await page.locator('[name=password]').fill('customer-test-password');
    await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
    await page.getByRole('heading',{name:'Đơn của tôi',exact:true}).waitFor();
    await page.goto(base + '/#/store/cart');
    await page.locator('[name=recipient]').fill('TEST QA');
    await page.locator('[name=phone]').fill('0900000000');
    await page.locator('[name=address_line]').fill('TEST fixture only');
    await page.locator('[name=locality]').fill('TEST');
    await page.getByRole('checkbox').check();
    const response = page.waitForResponse(r => cleanPath(r.url()) === '/api/v1/store/orders' && r.request().method() === 'POST');
    await page.getByRole('button',{name:'Đặt hàng',exact:true}).click();
    const r = await response; assert.equal(r.status(), 201);
    const order = await r.json(); assert.equal(order.total_vnd, selected.sale_vnd);
    const orders = await (await context.request.get(base + '/api/v1/store/orders')).json();
    const saved = orders.find(o => o.id === order.id); assert.equal(saved.payment_state, 'unpaid'); assert.equal(saved.payment_method, 'cod');
    const guest = await browser.newContext();
    assert.equal((await guest.request.get(base + '/api/v1/store/orders')).status(), 401); await guest.close();
    result.test_order_id = order.id;
  });
  await check('browser-errors-mobile', ['Inspect captured console/network events', 'Check viewport 390px'], async () => {
    await page.goto(base + '/#/store');
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    // Console errors caused by expected 401 probes are represented by the permission check.
    assert(!result.logs.some(e => ['pageerror','http_error','network_error','console_error'].includes(e.kind)));
  });
} catch (e) {
  result.checks.push({name:'runner',status:'BLOCKED',url:base,steps:['Launch Playwright and verify environment'],code:e.blocked ? e.message : 'browser_unavailable'});
} finally {
  await browser?.close();
  result.status = result.checks.some(c => c.status === 'FAIL') ? 'FAIL' : result.checks.some(c => c.status === 'BLOCKED') ? 'BLOCKED' : 'PASS';
  result.logs = result.logs.slice(0,80);
  fs.writeFileSync(path.join(out,'result.json'), JSON.stringify(result,null,2));
  console.log(JSON.stringify({status:result.status,checks:result.checks.map(c=>({name:c.name,status:c.status,code:c.code}))}));
}
