// DEMO is read-only. Customer/order writes require the isolated TEST identity below.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';

const fixture = process.argv.includes('--test');
const base = fixture ? 'http://127.0.0.1:4181' : 'http://127.0.0.1:4180';
const out = process.env.QA_STOREFRONT_OUTPUT || `output/storefront-redesign/${fixture ? 'test' : 'browser'}`;
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'vi-VN', timezoneId: 'Asia/Ho_Chi_Minh' });
const page = await context.newPage(); page.setDefaultTimeout(10000);
const checks = [], errors = [], writes = [], measurements = {};
let injected = false;
page.on('pageerror', e => errors.push(e.name));
page.on('response', r => { if (r.url().startsWith(base + '/api/') && r.status() >= 500 && !injected) errors.push(`HTTP${r.status()} ${new URL(r.url()).pathname}`); });
await context.route('**/api/v1/store/**', async route => {
  const request = route.request();
  if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method())) {
    writes.push({ method: request.method(), path: new URL(request.url()).pathname });
    if (!fixture) return route.abort('blockedbyclient');
  }
  return route.continue();
});
async function check(name, action) {
  try { await action(); checks.push({ name, status: 'PASS' }); }
  catch (e) { checks.push({ name, status: 'FAIL', reason: e.name, detail: e.name === 'AssertionError' ? e.message.slice(0, 180) : 'Browser step did not complete' }); }
}
async function go(route) { const url = base + '/#/' + route; if (page.url() === url) await page.reload(); else await page.goto(url); }
async function fits() { assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Horizontal overflow'); }
async function fitsAllWidths() {
  for (const width of [1440, 1280, 320, 390, 414, 480]) { await page.setViewportSize({ width, height: width < 760 ? 896 : 1000 }); await fits(); }
}
async function capture(name) {
  await page.evaluate(async () => {
    await Promise.all([...document.images].filter(i => i.getBoundingClientRect().top < innerHeight).map(i => i.complete ? Promise.resolve() : new Promise(resolve => {
      i.addEventListener('load', resolve, { once: true }); i.addEventListener('error', resolve, { once: true }); setTimeout(resolve, 12000);
    })));
  });
  const scope = await page.locator('dialog[open]').count() ? page.locator('dialog[open]') : page.locator('main');
  await page.screenshot({ path: `${out}/${name}.png`, animations: 'disabled', maskColor: '#e2e8e4', mask: [scope.locator('[name=email], [name=password], [name=recipient], [name=phone], [name=address_line], [name=locality]')] });
}
async function ready() { await page.locator('.retail-card').first().waitFor(); }
async function search(value) { await page.getByRole('searchbox', { name: 'Sản phẩm', exact: true }).fill(value); await page.getByRole('button', { name: 'Tìm kiếm', exact: true }).click(); }
const name = item => item.name_vi || item.name;
const money = value => new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND', maximumFractionDigits: 0 }).format(value);
let runtime, products, selected;
try {
  runtime = await (await context.request.get(base + '/api/v1/store/status')).json();
  assert.equal(runtime.revision, execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8', windowsHide: true }).trim());
  if (fixture) { assert.equal(runtime.environment, 'TEST'); assert.equal(runtime.test_environment, true); assert.equal(runtime.database, process.env.QA_STOREFRONT_DATABASE || 'retailops_test_storefront_browser_20261209_a'); }
  else { assert.equal(runtime.environment, 'DEMO'); assert.equal(runtime.database, 'retailops_demo'); }
  products = [];
  for (let offset = 0; offset < 1000; offset += 100) {
    const response = await context.request.get(`${base}/api/v1/store/products?limit=100&offset=${offset}`); assert.equal(response.status(), 200);
    const data = await response.json(); products.push(...data.items); if (!data.has_more) break;
  }
  selected = products.find(p => p.can_order && (!fixture || p.sku.startsWith('TEST-'))); assert(selected);
  await check('catalog-published-identity-prices-stock-unchanged', async () => {
    if (fixture) return assert(selected.sku.startsWith('TEST-'));
    const baseline = process.env.QA_STOREFRONT_BASELINE || 'output/storefront-redesign/public-before.json';
    const old = JSON.parse(fs.readFileSync(baseline, 'utf8'));
    assert.equal(products.length, old.length); assert.equal(products.filter(p => p.can_order).length, old.filter(p => p.can_order).length);
    for (const product of products) for (const key of ['sku', 'barcode', 'name', 'name_vi', 'brand', 'package', 'category', 'image_url', 'sale_vnd', 'available', 'stock_unit', 'can_order'])
      assert.deepEqual(product[key], old.find(p => p.id === product.id)?.[key], `Published field changed: ${key}`);
  });
  if (!fixture) {
    for (const width of [1440, 1280, 320, 390, 414, 480]) {
      const mobile = width < 760;
      await check(`listing-layout-and-primary-actions-${width}`, async () => {
        await page.setViewportSize({ width, height: mobile ? 896 : 1000 }); await go('store'); await ready(); await fits();
        const geometry = await page.locator('.retail-grid').evaluate(grid => {
          const cards = [...grid.querySelectorAll('.retail-card')]; const first = cards[0].getBoundingClientRect();
          return { columns: cards.filter(c => c.getBoundingClientRect().top === first.top).length, firstProductTop: first.top,
            firstButtonBottom: cards[0].querySelector('button').getBoundingClientRect().bottom,
            buttonHeights: cards.slice(0, 4).map(c => c.querySelector('button').getBoundingClientRect().height) };
        });
        assert.equal(geometry.columns, mobile ? 2 : 4); assert(geometry.buttonHeights.every(h => h >= 44));
        if (mobile) assert(geometry.firstButtonBottom <= 824, 'First purchase action under mobile navigation');
        measurements[width] = geometry; await capture(`store-${width}`);
        const completedImages = await page.locator('.retail-card .retail-photo').evaluateAll(photos => photos.filter(photo => {
          const image = photo.querySelector('img'); return image?.complete && image.naturalWidth > 0;
        }).map(photo => ({ placeholder: !!photo.querySelector('.store-photo-loading') })));
        assert(completedImages.every(image => !image.placeholder), 'Cached image hidden behind loading state');
      });
      await check(`sku-search-empty-reset-and-filters-${width}`, async () => {
        await search(selected.barcode || selected.sku); await page.waitForFunction(() => document.querySelectorAll('.retail-card').length === 1);
        assert.equal(await page.locator('.retail-card > a').getAttribute('href'), `#/store/products/${selected.id}`); await fits();
        await search('NO-MATCH-STOREFRONT-TEST-000'); await page.getByRole('heading', { name: 'Không tìm thấy sản phẩm' }).waitFor();
        assert.equal(await page.locator('.ds-empty > :is(h2,h3)').evaluate(e => e.tagName), 'H2');
        await page.locator('.ds-empty').getByRole('button', { name: 'Xóa bộ lọc' }).click(); await ready();
        assert.equal(await page.locator('[name=q]').inputValue(), '');
        if (mobile) await page.getByRole('button', { name: /Bộ lọc sản phẩm/ }).click();
        await page.getByRole('combobox', { name: 'Thương hiệu', exact: true }).selectOption({ index: 1 });
        await page.getByRole('button', { name: 'Áp dụng', exact: true }).click(); await page.waitForURL(/brand=/); await fits();
      });
      await check(`detail-cart-account-and-chat-${width}`, async () => {
        await go(`store/products/${selected.id}`); await page.getByRole('heading', { name: name(selected), exact: true }).waitFor(); await fits();
        await page.locator('.retail-extra summary').click(); assert((await page.locator('.retail-extra').innerText()).includes(selected.sku));
        await page.getByRole('button', { name: 'Thêm vào giỏ', exact: true }).click();
        await page.locator('.store-header a[href="#/store/cart"]').count(); await go('store/cart');
      await page.locator('.retail-cart-line').waitFor(); await page.waitForFunction(() => !document.querySelector('.store-totals').textContent.includes('Đang kiểm tra')); await fits(); if ([1440, 390].includes(width)) await capture(`cart-${width}`);
        await go('store/account'); await page.getByRole('heading', { name: 'Đăng nhập', exact: true }).waitFor(); await fits();
        await page.locator('.shopping-launcher').click(); const dialog = page.getByRole('dialog', { name: 'Trợ lý mua hàng', exact: true }); await dialog.waitFor();
        const close = dialog.getByRole('button', { name: 'Đóng chi tiết', exact: true }); assert((await close.boundingBox()).height >= 44);
        for (let i = 0; i < 8; i++) await page.keyboard.press('Tab');
        assert(await dialog.evaluate(d => d.contains(document.activeElement)));
        assert(await page.locator('.store-search input').evaluate(e => e.closest('.retail-shell').querySelector('dialog[open]') !== null));
        await fits(); if ([1440, 390].includes(width)) await capture(`chat-${width}`);
        await page.keyboard.press('Escape'); assert.equal(await page.locator('dialog[open]').count(), 0);
        assert(await page.locator('.shopping-launcher').evaluate(e => e === document.activeElement));
      });
    }
    await check('pagination-back-and-category-selection', async () => {
      await page.setViewportSize({ width: 1440, height: 1000 }); await go('store'); await ready();
      const first = await page.locator('.retail-card > a').first().getAttribute('href');
      await page.getByRole('button', { name: 'Trang sau', exact: true }).click(); await page.waitForURL(/offset=12/); await ready();
      assert.notEqual(await page.locator('.retail-card > a').first().getAttribute('href'), first);
      await page.goBack(); await ready(); assert.equal(await page.locator('.retail-card > a').first().getAttribute('href'), first);
      await page.getByRole('navigation', { name: 'Danh mục sản phẩm', exact: true }).getByRole('button', { name: 'Đồ uống', exact: true }).click();
      await page.waitForURL(/category=/); await ready(); assert.equal(await page.getByRole('heading', { level: 1 }).innerText(), 'Đồ uống');
    });
    await check('unavailable-product-and-source-remain-explicit', async () => {
      const unavailable = products.find(p => !p.can_order); assert(unavailable);
      await go(`store?q=${encodeURIComponent(unavailable.sku)}`); await ready();
      assert(await page.locator('.retail-card button').first().isDisabled());
      await go(`store/products/${unavailable.id}`); await page.getByRole('button', { name: 'Thêm vào giỏ', exact: true }).waitFor();
      assert(await page.getByRole('button', { name: 'Thêm vào giỏ', exact: true }).isDisabled());
      assert((await page.locator('.retail-purchase').innerText()).includes('Chưa thể đặt hàng'));
      await page.locator('.retail-extra summary').click(); assert((await page.locator('.retail-extra').innerText()).includes(unavailable.sku));
    });
    await check('cart-total-quantity-persistence-remove-empty', async () => {
      await page.evaluate(() => localStorage.removeItem('retailops-cart-v1')); await page.reload(); await go(`store/products/${selected.id}`);
      await page.getByRole('spinbutton').fill('2'); await page.getByRole('button', { name: 'Thêm vào giỏ', exact: true }).click(); await go('store/cart');
      await page.getByRole('spinbutton').waitFor(); assert.equal(await page.getByRole('spinbutton').inputValue(), '2');
      await page.waitForFunction(() => !document.querySelector('.store-totals').textContent.includes('Đang kiểm tra'));
      assert((await page.locator('.store-total').innerText()).includes(money(selected.sale_vnd * 2)));
      await page.reload(); await page.getByRole('spinbutton').waitFor(); assert.equal(await page.getByRole('spinbutton').inputValue(), '2');
      await page.getByRole('spinbutton').fill('1'); await page.waitForFunction(() => !document.querySelector('.store-totals').textContent.includes('Đang kiểm tra'));
      assert((await page.locator('.store-total').innerText()).includes(money(selected.sale_vnd)));
      await page.getByRole('button', { name: /^Bỏ .* khỏi giỏ$/ }).click(); await page.getByRole('heading', { name: 'Giỏ chưa có sản phẩm' }).waitFor();
      assert.equal(await page.locator('.ds-empty > :is(h2,h3)').evaluate(e => e.tagName), 'H2');
      await page.getByRole('link', { name: 'Chọn sản phẩm', exact: true }).click(); await ready();
    });
    await check('loading-api-error-retry-and-image-fallback-injected', async () => {
      injected = true;
      await page.route('**/api/v1/store/products?*', route => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Lỗi TEST được mô phỏng' }) }));
      await go('store?q=TEST-FAIL'); await page.getByRole('alert').waitFor(); assert((await page.getByRole('alert').innerText()).includes('Lỗi TEST'));
      await page.unroute('**/api/v1/store/products?*');
      await page.route('**/api/v1/store/products?*', async route => { await new Promise(r => setTimeout(r, 700)); await route.continue(); });
      await page.getByRole('button', { name: 'Thử lại', exact: true }).click(); await page.getByText('Đang tải dữ liệu…', { exact: true }).waitFor();
      await page.getByRole('heading', { name: 'Không tìm thấy sản phẩm', exact: true }).waitFor();
      await page.unroute('**/api/v1/store/products?*'); await go('store'); await ready();
      await page.route('https://images.openfoodfacts.org/**', route => route.abort()); await page.reload(); await ready();
      await page.locator('.retail-photo').first().getByText('Chưa có ảnh sản phẩm').waitFor(); await page.unroute('https://images.openfoodfacts.org/**');
      injected = false;
    });
    await check('keyboard-skip-link-and-basic-performance', async () => {
      await go('store'); await ready(); await page.keyboard.press('Control+Home');
      await page.locator('.skip-link').focus(); await page.keyboard.press('Enter'); assert(await page.locator('main').evaluate(e => e === document.activeElement));
      measurements.navigation = await page.evaluate(() => {
        const n = performance.getEntriesByType('navigation')[0]; return { domContentLoadedMs: Math.round(n.domContentLoadedEventEnd), loadMs: Math.round(n.loadEventEnd), transferBytes: n.transferSize };
      });
      assert.match(await page.locator('.retail-test-banner').innerText(), /DEMO.*Không thu tiền/);
    });
    await check('measured-contrast-and-mobile-navigation-clearance', async () => {
      const contrast = await page.locator('.retail-card button').first().evaluate(button => {
        const style = getComputedStyle(button);
        const luminance = value => {
          const c = value.match(/\d+(?:\.\d+)?/g).slice(0, 3).map(Number).map(v => {const s = v / 255; return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4});
          return c[0] * .2126 + c[1] * .7152 + c[2] * .0722;
        };
        const a = luminance(style.color), b = luminance(style.backgroundColor); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
      });
      assert(contrast >= 4.5); measurements.primaryButtonContrast = Math.round(contrast * 100) / 100;
      await page.setViewportSize({ width: 390, height: 896 }); await go('store'); await ready();
      await page.locator('.retail-card button').first().scrollIntoViewIfNeeded();
      const button = await page.locator('.retail-card button').first().boundingBox(); const nav = await page.locator('.store-mobile-nav').boundingBox();
      assert(button.y + button.height <= nav.y); await fits();
      await go('store/orders'); await page.getByRole('heading', { name: 'Đơn của tôi', exact: true }).waitFor(); await fits();
      assert(await page.locator('main').getByRole('link', { name: 'Đăng nhập', exact: true }).isVisible());
      await go('store/support'); await page.getByRole('heading', { name: 'Hỗ trợ mua hàng', exact: true }).waitFor(); await fits();
    });
  } else {
    await check('test-register-restore-addresses-and-logout', async () => {
      await go('store/account'); await page.getByRole('button', { name: 'Tạo tài khoản mới', exact: true }).click();
      const email = `storefront-${Date.now()}@example.invalid`;
      await page.locator('[name=email]').fill(email); await page.locator('[name=password]').fill('storefront-test-password');
      await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click(); await page.getByRole('heading', { name: 'Đơn của tôi', exact: true }).waitFor();
      await page.getByRole('heading', { name: 'Chưa có đơn hàng', level: 2, exact: true }).waitFor();
      await page.reload(); await page.getByRole('heading', { name: 'Đơn của tôi', exact: true }).waitFor();
      await go('store/addresses'); await page.locator('[name=recipient]').waitFor(); await fitsAllWidths();
      await page.locator('[name=recipient]').fill('TEST Người nhận'); await page.locator('[name=phone]').fill('0900000000');
      await page.locator('[name=address_line]').fill('TEST fixture address'); await page.locator('[name=locality]').fill('TEST');
      await page.getByRole('button', { name: 'Lưu địa chỉ', exact: true }).click(); await page.getByRole('button', { name: 'Sửa', exact: true }).waitFor();
      await page.getByRole('button', { name: 'Sửa', exact: true }).click(); await page.locator('[name=recipient]').fill('TEST Đã sửa'); await page.getByRole('button', { name: 'Lưu địa chỉ', exact: true }).click();
      await page.waitForFunction(() => [...document.querySelectorAll('li')].some(li => li.textContent.includes('TEST Đã sửa')));
      await page.getByRole('button', { name: 'Xóa', exact: true }).click(); await page.waitForFunction(() => document.querySelectorAll('.retail-panel li').length === 0);
      await go('store/account'); await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click(); await page.getByRole('heading', { name: 'Đăng nhập', exact: true }).waitFor();
      await fitsAllWidths();
      await page.locator('[name=email]').fill(email); await page.locator('[name=password]').fill('storefront-test-password');
      await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click(); await page.getByRole('heading', { name: 'Đơn của tôi', exact: true }).waitFor();
    });
    for (const fulfillment of ['pickup', 'delivery']) await check(`test-browser-cod-${fulfillment}-order-and-cancel`, async () => {
      await page.setViewportSize({ width: fulfillment === 'pickup' ? 1440 : 390, height: 1000 });
      await go(`store/products/${selected.id}`); await page.getByRole('button', { name: 'Thêm vào giỏ', exact: true }).click(); await go('store/cart');
      await page.locator('[name=recipient]').waitFor();
      await page.getByRole('combobox', { name: 'Phương thức nhận', exact: true }).selectOption(fulfillment);
      await page.locator('[name=recipient]').fill('TEST Người nhận'); await page.locator('[name=phone]').fill('0900000000');
      await page.locator('[name=address_line]').fill('TEST browser fixture only'); await page.locator('[name=locality]').fill('TEST'); await page.getByRole('checkbox').check();
      await fitsAllWidths(); await page.setViewportSize({ width: fulfillment === 'pickup' ? 1440 : 390, height: 1000 }); await capture(`checkout-${fulfillment}`);
      if (fulfillment === 'delivery') assert((await page.locator('.store-totals').innerText()).includes('Chờ báo phí'));
      const saved = page.waitForResponse(r => r.url().endsWith('/api/v1/store/orders') && r.request().method() === 'POST');
      await page.getByRole('button', { name: 'Đặt hàng', exact: true }).click(); const response = await saved; assert.equal(response.status(), 201);
      const order = await response.json(); assert.equal(order.total_vnd, selected.sale_vnd);
      await page.getByRole('heading', { name: 'Đơn của tôi', exact: true }).waitFor();
      const row = page.locator('.retail-rows > li').filter({ hasText: order.id }); await row.getByRole('button', { name: 'Xem chi tiết', exact: true }).click();
      const drawer = page.getByRole('dialog', { name: 'Chi tiết đơn hàng', exact: true }); await drawer.locator('.ds-business-id code').waitFor();
      await fitsAllWidths(); await page.setViewportSize({ width: fulfillment === 'pickup' ? 1440 : 390, height: 1000 });
      assert((await drawer.innerText()).includes(order.id)); assert((await drawer.innerText()).includes('Chưa thanh toán'));
      if (fulfillment === 'delivery') assert((await drawer.innerText()).includes('Chưa báo phí'));
      await fits(); await capture(`order-${fulfillment}`); await page.keyboard.press('Escape');
      await row.getByRole('button', { name: 'Hủy giữ hàng', exact: true }).click();
      await page.waitForFunction(id => [...document.querySelectorAll('.retail-rows > li')].some(li => li.textContent.includes(id) && li.textContent.includes('Đã hủy')), order.id);
      const guest = await browser.newContext(); assert.equal((await guest.request.get(base + '/api/v1/store/orders')).status(), 401); await guest.close();
    });
    await check('test-local-chat-grounded-answer-and-source', async () => {
      await go('store'); await ready();
      await page.locator('.shopping-launcher').click(); await page.locator('[name=question]').fill('Thanh toán COD như thế nào?');
      const pending = page.waitForResponse(r => r.url().endsWith('/api/v1/store/support') && r.request().method() === 'POST');
      await page.getByRole('button', { name: 'Gửi', exact: true }).click(); const response = await pending; assert.equal(response.status(), 200);
      const answer = await response.json(); assert.equal(answer.mode, 'local'); assert(answer.citations.length > 0); await page.locator('.shopping-answer').waitFor();
      assert.equal(await page.locator('.shopping-answer').innerText(), answer.answer); await page.keyboard.press('Escape');
    });
    await check('test-shopping-conversation-and-confirmed-cart', async () => {
      await page.evaluate(() => localStorage.removeItem('retailops-cart-v1')); await page.reload();
      await go('store'); await ready(); await page.locator('.shopping-launcher').click();
      async function askChat(question) {
        await page.locator('[name=question]').fill(question);
        const pending = page.waitForResponse(r => r.url().endsWith('/api/v1/store/support') && r.request().method() === 'POST');
        await page.getByRole('button', {name:'Gửi', exact:true}).click();
        const response = await pending; assert.equal(response.status(), 200);
        const reply = await response.json();
        await page.waitForFunction(q => [...document.querySelectorAll('.shopping-turn .shopping-question')].some(p => p.textContent === q), question);
        return reply;
      }
      const hi = await askChat('hi');
      assert.equal(hi.intent, 'greeting'); assert.equal(hi.items.length, 0); assert.equal(hi.attempts.length, 0);
      const reply = await askChat('Thêm 1 ' + selected.sku + ' vào giỏ');
      assert.equal(reply.intent, 'cart'); assert.equal(reply.items[0].id, selected.id); assert.equal(reply.attempts.length, 0);
      const card = page.locator('.shopping-turn').last().locator('.shopping-product-card').first();
      await card.getByRole('button', {name:/Thêm 1 vào giỏ/}).click();
      await page.getByText(/Đã thêm 1 × .* vào giỏ/).waitFor();
      await page.keyboard.press('Escape'); await go('store/cart');
      await page.locator('.retail-cart-line').waitFor();
      assert.equal(await page.getByRole('spinbutton').inputValue(), '1');
      await page.getByRole('button', { name: /^Bỏ .* khỏi giỏ$/ }).click();
      await page.getByRole('heading', { name:'Giỏ chưa có sản phẩm', exact:true }).waitFor();
    });
  }
  await check('no-uncaught-errors-or-unapproved-demo-writes', async () => { assert.deepEqual(errors, []); if (!fixture) assert.deepEqual(writes, []); });
} catch (e) {
  checks.push({ name: 'environment-setup', status: 'FAIL', reason: e.name, detail: e.name === 'AssertionError' ? e.message.slice(0, 180) : 'Setup did not complete' });
} finally {
  await browser.close();
  const result = { environment: runtime?.environment, revision: runtime?.revision, mode: fixture ? 'synthetic-TEST' : 'read-only-DEMO', checks, measurements, errors, writes,
    products: products?.length, buyable: products?.filter(p => p.can_order).length,
    limitations: ['Local Edge emulation; no customer validation, iOS device or screenreader certification.', '503, loading delay and image failure are injected; no DEMO chat/provider call.', 'Payment adapter/signature and stock races are covered by PostgreSQL fixture tests.'] };
  fs.writeFileSync(`${out}/results.json`, JSON.stringify(result, null, 2));
  console.log(JSON.stringify({ passed: checks.filter(c => c.status === 'PASS').length, failed: checks.filter(c => c.status === 'FAIL'), errors, writes: writes.length, environment: runtime?.environment }));
  if (checks.some(c => c.status === 'FAIL')) process.exitCode = 1;
}
