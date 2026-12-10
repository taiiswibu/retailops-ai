// Read-only browser evidence. Only the existing staff login/session is written.
// Run from the repository root. No traces, profiles, orders, approvals or providers.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';

const before = process.argv.includes('--before'), stage = before ? 'before' : 'after';
const base = 'http://127.0.0.1:4180', out = process.env.QA_DESIGN_SYSTEM_OUTPUT || 'output/playwright/design-system';
fs.mkdirSync(out, {recursive:true});
const browser = await chromium.launch({channel:'msedge',headless:true});
const context = await browser.newContext({viewport:{width:1440,height:1000},timezoneId:'Pacific/Honolulu'});
const page = await context.newPage();
page.setDefaultTimeout(12000);
const checks = [], errors = [], mutations = [], measurements = {};
page.on('pageerror', () => errors.push('pageerror'));
page.on('response', r => { if(r.url().startsWith(base) && r.status() >= 500) errors.push(`http${r.status()}`); });
page.on('request', r => { if(r.url().startsWith(base) && !['GET','HEAD','OPTIONS'].includes(r.method())) mutations.push(new URL(r.url()).pathname); });
async function check(name, fn) {
  try { await fn(); checks.push({name,status:'PASS'}); }
  catch(e) { checks.push({name,status:'FAIL',reason:e.name,detail:e.name==='AssertionError'?String(e.message).slice(0,180):'Browser step did not complete'}); }
}
async function capture(name, orders = false) {
  const dialogVisible=await page.locator('dialog[open]').count();
  await page.evaluate(async()=>{
    window.scrollTo(0,0); document.querySelector('dialog[open]')?.scrollTo(0,0);
    await Promise.all([...document.images].filter(img=>img.getBoundingClientRect().top<innerHeight)
      .map(img=>img.complete ? Promise.resolve() : new Promise(resolve=>{
        img.addEventListener('load',resolve,{once:true}); img.addEventListener('error',resolve,{once:true}); setTimeout(resolve,5000);
      })));
  });
  await page.screenshot({path:`${out}/${stage}-${name}.png`,mask:[
    page.locator('input[type=password],[name=username]'),
    ...(!dialogVisible ? [page.locator('.admin-user,.admin-header > span'),page.locator('td').filter({hasText:/@/})] : []),
    ...(orders ? dialogVisible ? [page.locator('.ds-dialog-body > section > p').nth(3)] : [page.locator('table tbody td:nth-child(3)')] : []),
  ],maskColor:'#e2e8e4'});
}
async function noOverflow() {
  assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth + 1), 'Page overflows viewport');
}
async function go(route) { await page.goto(base + '/#/' + route); }
try {
  const runtime = await (await context.request.get(base+'/api/v1/store/status')).json();
  assert.equal(runtime.environment,'DEMO'); assert.equal(runtime.database,'retailops_demo');
  assert.equal(runtime.revision,execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',windowsHide:true}).trim());
  const catalog = [];
  for(let offset=0; offset<1000; offset+=100) {
    const response = await context.request.get(`${base}/api/v1/store/products?limit=100&offset=${offset}`);
    assert.equal(response.status(),200); const data = await response.json(); catalog.push(...data.items); if(!data.has_more) break;
  }
  const fields = catalog.map(({id,sku,barcode,name,name_vi,brand,category,package:pack,image_url,sale_vnd,available,stock_unit,version})=>
    ({id,sku,barcode,name,name_vi,brand,category,package:pack,image_url,sale_vnd,available,stock_unit,version})).sort((a,b)=>a.id.localeCompare(b.id));
  const profile = {total:catalog.length,buyable:catalog.filter(p=>p.can_order).length,missingPackage:catalog.filter(p=>!p.package?.trim()).length,
    buyableMissingPackage:catalog.filter(p=>p.can_order&&!p.package?.trim()).length,
    missingBrand:catalog.filter(p=>!p.brand?.trim()).length,missingNameVi:catalog.filter(p=>!p.name_vi?.trim()).length,
    missingCategory:catalog.filter(p=>!p.category?.trim()).length,missingImage:catalog.filter(p=>!p.image_url?.trim()).length,
    catalogSha256:createHash('sha256').update(JSON.stringify(fields)).digest('hex')};
  fs.writeFileSync(`${out}/${stage}-catalog.json`,JSON.stringify(profile,null,2));
  await check('public-store-desktop-mobile', async()=>{
    await go('store'); await page.locator('.retail-card').first().waitFor();
    for(const width of [1440,390,320]) { await page.setViewportSize({width,height:width===1440?1000:844}); await noOverflow(); await capture(`store-${width}`); }
  });
  if(!before) await check('cart-quantity-money-reload-remove',async()=>{
    const product=catalog.find(item=>item.can_order); assert(product);
    await go(`store/products/${product.id}`); await page.locator('.retail-purchase input').fill('2');
    await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).click(); await go('store/cart');
    const expected=new Intl.NumberFormat('vi-VN',{style:'currency',currency:'VND'}).format(product.sale_vnd*2);
    await page.locator('.retail-cart-line').waitFor();
    await page.waitForFunction(total=>[...document.querySelectorAll('p')].some(p=>p.textContent.includes('Tổng tiền hàng:')&&p.textContent.includes(total)),expected);
    await page.reload(); await page.locator('.retail-cart-line').waitFor();
    assert.equal(await page.locator('.retail-cart-line input[type=number]').inputValue(),'2');
    await capture('cart-390'); await page.getByRole('button',{name:'Bỏ',exact:true}).click();
    assert.equal(await page.locator('.retail-cart-line').count(),0);
  });
  await page.setViewportSize({width:1440,height:1000});
  await check('guest-staff-denied',async()=>{ assert.equal((await context.request.get(base+'/api/v1/store/staff/order-management')).status(),401); });
  await go('admin');
  const credential = process.env.QA_STAFF_CREDENTIAL;
  assert(credential && path.isAbsolute(credential),'Set QA_STAFF_CREDENTIAL to the existing DPAPI credential file');
  const password = execFileSync('pwsh.exe',['-NoProfile','-Command',
    '(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim();
  await page.locator('[name=username]').fill('demo-admin'); await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'Vào quản trị',exact:true}).click(); await page.locator('.admin-shell').waitFor();
  const source=fs.readFileSync('frontend/src/AdminPortal.tsx','utf8');
  const routes=[...source.slice(source.indexOf('const groups ='),source.indexOf('const primaryPages')).matchAll(/\["([a-z-]+)",/g)].map(match=>match[1]);
  const screenshots=new Set(['dashboard','catalog','orders','agents','approvals','inventory','purchases']);
  for(const route of routes) await check(`admin-${route}-responsive`,async()=>{
    await go(`admin/${route}`); await page.locator('.admin-content h1').waitFor();
    await page.waitForFunction(()=>!Array.from(document.querySelectorAll('[role=status]')).some(el=>el.getClientRects().length>0 && /Đang tải/.test(el.textContent)));
    for(const width of [1440,390,320]) { await page.setViewportSize({width,height:width===1440?1000:844}); await noOverflow(); if(width!==320 && screenshots.has(route)) await capture(`${route}-${width}`,route==='orders'); }
  });
  if(!before) {
    await page.setViewportSize({width:1440,height:1000});
    await check('catalog-drawer-focus-and-form-contract',async()=>{
      await go('admin/catalog'); const trigger=page.getByRole('button',{name:'Chi tiết',exact:true}).first(); await trigger.click();
      const dialog=page.getByRole('dialog'); await dialog.waitFor();
      await dialog.locator('[name=evidence]').waitFor();
      assert.equal(await dialog.locator('[name=operation] option[value=publish]').count(),1);
      assert(await dialog.locator('[name=evidence]').getAttribute('required')!==null);
      assert(await dialog.evaluate(el=>el.contains(document.activeElement)));
      for(let i=0;i<35;i++) { await page.keyboard.press('Tab'); assert(await dialog.evaluate(el=>el.contains(document.activeElement))); }
      await capture('catalog-drawer-1440'); await page.setViewportSize({width:390,height:844}); await noOverflow(); await capture('catalog-drawer-390');
      await page.keyboard.press('Escape'); assert.equal(await page.getByRole('dialog').count(),0); assert(await trigger.evaluate(el=>el===document.activeElement));
    });
    await check('order-detail-full-id-and-status',async()=>{
      await go('admin/orders'); await page.getByRole('button',{name:'Chi tiết / xử lý',exact:true}).first().click();
      await page.getByRole('dialog').locator('h3').first().waitFor();
      await noOverflow(); await capture('order-drawer-390',true); await page.keyboard.press('Escape');
    });
    await check('components-modal-tabs-dropdown-states',async()=>{
      await go('admin/design-system'); await page.getByRole('button',{name:'Mở modal kiểm tra',exact:true}).click();
      const dialog=page.getByRole('dialog'); await dialog.waitFor(); await page.keyboard.press('Tab');
      assert(await dialog.evaluate(el=>el.contains(document.activeElement))); await page.keyboard.press('Escape');
      assert.equal(await page.getByRole('button',{name:'Mở modal kiểm tra',exact:true}).evaluate(el=>el===document.activeElement),true);
      await page.getByRole('button',{name:'Mở drawer kiểm tra',exact:true}).click(); await page.getByRole('dialog').waitFor(); await noOverflow(); await capture('component-drawer-390'); await page.keyboard.press('Escape');
      await page.locator('.ds-dropdown summary').click(); await page.keyboard.press('Tab'); await page.keyboard.press('Escape');
      assert.equal(await page.locator('.ds-dropdown').getAttribute('open'),null);
      const controls=page.getByRole('tab',{name:'Điều khiển',exact:true}); await controls.focus();
      await page.keyboard.press('ArrowRight'); assert.equal(await page.getByRole('tab',{name:'Dữ liệu và bảng',exact:true}).getAttribute('aria-selected'),'true');
      await page.keyboard.press('ArrowLeft'); assert.equal(await controls.getAttribute('aria-selected'),'true'); await page.keyboard.press('End');
      assert.equal(await page.getByRole('tab',{name:'Trạng thái',exact:true}).getAttribute('aria-selected'),'true');
      await page.getByRole('button',{name:'Thử lại',exact:true}).click(); assert.equal(await page.getByRole('combobox',{name:'Tình huống hiển thị'}).inputValue(),'loading');
      await page.getByRole('tab',{name:'Dữ liệu và bảng',exact:true}).click(); await page.locator('.ds-table-region tbody tr').first().waitFor();
      const first=(await page.locator('.ds-table-region tbody').innerText()); await page.getByRole('button',{name:'Trang sau',exact:true}).click();
      await page.waitForFunction(old=>document.querySelector('.ds-table-region tbody')?.innerText!==old,first);
      await page.locator('.ds-table-region tbody tr').first().waitFor();
      for(const width of [1440,390,320]) { await page.setViewportSize({width,height:844}); await noOverflow(); await capture(`components-${width}`); }
    });
    await check('mobile-navigation-keyboard',async()=>{
      await page.setViewportSize({width:390,height:844}); await page.getByRole('button',{name:'Mở điều hướng',exact:true}).click();
      assert.equal(await page.getByRole('button',{name:'Mở điều hướng',exact:true}).getAttribute('aria-expanded'),'true');
      assert(await page.locator('.admin-sidebar').evaluate(el=>el.contains(document.activeElement)));
      await page.keyboard.press('Escape'); assert.equal(await page.getByRole('button',{name:'Mở điều hướng',exact:true}).getAttribute('aria-expanded'),'false');
    });
    await check('primary-button-size-and-text-contrast',async()=>{
      await go('admin/design-system');
      await page.getByRole('tab',{name:'Điều khiển',exact:true}).click();
      const button=page.getByRole('button',{name:'Mở modal kiểm tra',exact:true});
      assert(await button.evaluate(el=>el.getBoundingClientRect().height>=44));
      const ratio=await button.evaluate(el=>{
        const color=value=>value.match(/\d+/g).slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
        const style=getComputedStyle(el), a=color(style.color),b=color(style.backgroundColor);
        return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
      });
      assert(ratio>=4.5); measurements.primaryButtonContrastRatio=Number(ratio.toFixed(2));
    });
    await check('catalog-network-error-and-loading-injection',async()=>{
      const pattern='**/api/v1/store/staff/products?*';
      await page.route(pattern,route=>route.abort()); await go('admin/catalog');
      await page.getByRole('alert').filter({hasText:'Chưa kết nối được máy chủ'}).waitFor(); await capture('catalog-error-injected');
      await page.unroute(pattern);
      let release; const gate=new Promise(resolve=>{release=resolve;});
      await page.route(pattern,async route=>{await gate;await route.continue();});
      try { await page.reload(); await page.getByRole('status').filter({hasText:'Đang tải dữ liệu'}).waitFor(); await capture('catalog-loading-injected'); }
      finally { release(); await page.unroute(pattern); }
      await page.getByRole('button',{name:'Chi tiết',exact:true}).first().waitFor();
    });
  }
  if(!before) await check('staff-session-logout-revokes-access',async()=>{
    await page.getByRole('button',{name:'Đăng xuất',exact:true}).click(); await page.getByRole('heading',{name:'Đăng nhập nhân viên',exact:true}).waitFor();
    assert.equal((await context.request.get(base+'/api/v1/store/staff/order-management')).status(),401);
  });
  await check('no-runtime-errors-or-business-writes',async()=>{
    assert.deepEqual(errors,[]); assert(mutations.every(p=>['/api/v1/store/staff/login','/api/v1/store/staff/logout'].includes(p)), 'Unexpected mutation');
  });
  fs.writeFileSync(`${out}/${stage}-results.json`,JSON.stringify({stage,revision:runtime.revision,checks,measurements,errors,businessWrites:mutations.filter(p=>!['/api/v1/store/staff/login','/api/v1/store/staff/logout'].includes(p)),profile,
    limitations:['Local Edge; not real iOS/screenreader/customer validation','No checkout, approval or catalog data mutation']},null,2));
  console.log(JSON.stringify({stage,pass:checks.filter(c=>c.status==='PASS').length,fail:checks.filter(c=>c.status==='FAIL'),profile}));
  if(checks.some(c=>c.status==='FAIL')) process.exitCode=1;
} finally { await browser.close(); }
