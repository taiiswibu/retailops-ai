// Read-only acceptance against DEMO. Login writes only a staff session.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';

const base = process.env.QA_BASE || 'http://127.0.0.1:4180';
const before = process.argv.includes('--before');
const out = process.env.QA_BACKOFFICE_OUTPUT || `output/playwright/backoffice-${before ? 'before' : 'after'}`;
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({channel:'msedge',headless:true});
const context = await browser.newContext({viewport:{width:1440,height:1000},locale:'vi-VN',timezoneId:'Asia/Ho_Chi_Minh'});
const page = await context.newPage(); page.setDefaultTimeout(12000);
const checks=[],errors=[],writes=[],sourceGaps=[];
page.on('pageerror',()=>errors.push('pageerror'));
page.on('response',r=>{if(r.url().startsWith(base+'/api/')&&r.status()>=500){const p=new URL(r.url()).pathname;if(p==='/api/v1/data/snapshot'&&r.status()===503)sourceGaps.push('No active historical snapshot');else errors.push(`HTTP${r.status()} ${p}`)}});
page.on('request',r=>{if(r.url().startsWith(base+'/api/')&&!['GET','HEAD','OPTIONS'].includes(r.method()))writes.push(new URL(r.url()).pathname)});
async function check(name, action){if(process.env.QA_CASE&&!new RegExp(process.env.QA_CASE).test(name))return;console.log(`CHECK ${name}`);try{await action();checks.push({name,status:'PASS'})}catch(e){checks.push({name,status:'FAIL',reason:e.name,detail:e.message.replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/ig,'[masked]').slice(-1600)});await capture(`failed-${name}`).catch(()=>{})}}
async function go(route){await page.goto(base+'/#/admin/'+route,{waitUntil:'domcontentloaded'});await page.locator('#admin-main h1').waitFor();await page.waitForTimeout(250)}
async function fits(){assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Page overflow')}
async function capture(name){await page.screenshot({path:`${out}/${name}.png`,mask:[page.locator('td').filter({hasText:/@/}),page.locator('input[type=password],[name=username]')],animations:'disabled'})}
try{
  await page.goto(base+'/#/admin');
  const credential=process.env.QA_STAFF_CREDENTIAL;assert(credential&&path.isAbsolute(credential));
  const password=execFileSync('pwsh.exe',['-NoProfile','-Command','(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim();
  await page.locator('[name=username]').fill('demo-admin');await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'Vào quản trị',exact:true}).click();await page.locator('.admin-shell').waitFor();
  if(before){for(const route of ['dashboard','orders','inventory','catalog']){await go(route);await capture(route)} }
  else {
    await check('eight-business-navigation-groups',async()=>{
      assert.deepEqual(await page.locator('nav[aria-label="Quản trị"] > a').allTextContents(),['Tổng quan','Đơn hàng','Sản phẩm','Kho hàng','Khách hàng','Báo cáo','AI Automation','Cài đặt']);
    });
    await check('dashboard-values-reconcile-to-source',async()=>{
      await go('dashboard');await page.getByRole('heading',{name:'Tiền thu và đối soát'}).waitFor();
      const p=await(await context.request.get(base+'/api/v1/store/staff/payments/summary')).json();
      const money=n=>new Intl.NumberFormat('vi-VN',{style:'currency',currency:'VND',maximumFractionDigits:0}).format(n).replace(/\s/g,'');
      const body=(await page.locator('#admin-main').innerText()).replace(/\s/g,'');
      assert(body.includes(money(p.collected_vnd)));assert(body.includes(money(p.outstanding_vnd)));
      assert.equal(await page.locator('#admin-main').getByText('Ngày giờ không hợp lệ',{exact:false}).count(),0);
      const s=await(await context.request.get(base+'/api/v1/store/staff/inventory/analytics')).json();
      const table=page.locator('.backoffice-section table');await table.waitFor();
      assert((await table.innerText()).includes(`${s.low_skus} SKU`));
      assert((await table.innerText()).includes(`${s.near_batches} lô`));
    });
    for(const route of ['dashboard','orders','catalog','inventory','purchases','suppliers','receipts','batches','expiry','stocktakes','movements','cost-history','customers','sales','products-bi','customers-bi','settings','audit']){
      await check(`route-${route}`,async()=>{await go(route);await page.locator('#admin-main .ds-loading').waitFor({state:'detached'});assert.equal(await page.locator('#admin-main [role=alert]').count(),0);await fits();if(['dashboard','inventory','catalog','orders'].includes(route))await capture(route)});
    }
    await check('inventory-drawer-identity-and-keyboard',async()=>{
      await go('inventory');const button=page.locator('.admin-table button').first();await button.click();
      const dialog=page.getByRole('dialog');await dialog.waitFor();assert(await dialog.locator('code').count()>0);assert(await dialog.getByRole('button',{name:/Sao chép/}).count()>0);
      await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});assert(await button.evaluate(el=>el===document.activeElement));
    });
    await check('orders-search-empty-reset',async()=>{
      await go('orders');const input=page.getByRole('textbox',{name:'Tìm mã đơn, email, người nhận'});await input.fill('NO-MATCH-TEST-V2');
      await page.getByText('Không có đơn phù hợp.',{exact:true}).waitFor();await input.fill('');await page.locator('.retail-order-table').waitFor();
    });
    await check('catalog-and-stock-show-product-names-and-images',async()=>{
      await go('catalog');await page.locator('.backoffice-product strong').first().waitFor();assert(await page.locator('.backoffice-product img').count()>0);
      await go('inventory');await page.locator('.backoffice-product strong').first().waitFor();assert(await page.locator('.backoffice-product img').count()>0);
      assert(await page.locator('.backoffice-product strong').evaluateAll(nodes=>nodes.every(node=>{const cell=node.closest('td').getBoundingClientRect();const range=document.createRange();range.selectNodeContents(node);return [...range.getClientRects()].every(r=>r.left>=cell.left&&r.right<=cell.right)})), 'Product names cross quantity columns');
    });
    await check('customer-profile-and-order-context',async()=>{
      await go('customers');await page.getByRole('button',{name:'Xem hồ sơ',exact:true}).first().click();
      const dialog=page.getByRole('dialog');await dialog.getByRole('heading',{name:'Đơn gần nhất'}).waitFor();
      assert((await dialog.getByRole('link',{name:'Mở hàng đợi đơn của khách'}).getAttribute('href')).startsWith('#/admin/orders?q='));
      await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
    });
    await check('historical-source-and-currency-boundary',async()=>{
      await go('history');await page.getByRole('navigation',{name:'Phân tích lịch sử'}).waitFor();
      assert.equal((await context.request.get(base+'/api/v1/data/snapshot')).status(),404);
      const result=await context.request.get(base+'/api/v1/store/staff/historical/data/snapshot');
      assert.equal(result.status(),200);
      assert.equal((await result.json()).currency,'GBP');
      await page.locator('.admin-meta').filter({hasText:'GBP'}).waitFor();
      await capture('history-source');
    });
    for(const width of [320,390,414,768,1280,1440])await check(`responsive-${width}`,async()=>{
      await page.setViewportSize({width,height:896});
      for(const route of ['dashboard','orders','catalog','inventory']){await go(route);await fits()}
      await go('inventory');if(width<900){await page.getByRole('button',{name:'Mở điều hướng',exact:true}).click();await page.getByRole('navigation',{name:'Quản trị',exact:true}).getByText('Báo cáo',{exact:true}).waitFor();await page.keyboard.press('Escape')}
      await capture(`inventory-${width}`);
    });
    await check('guest-denied-staff-data',async()=>{const guest=await browser.newContext();try{assert.equal((await guest.request.get(base+'/api/v1/store/staff/bi')).status(),401)}finally{await guest.close()}});
    await check('storefront-catalog-search-detail-cart-regression',async()=>{
      const baseline=JSON.parse(fs.readFileSync(process.env.QA_BACKOFFICE_BASELINE || 'output/catalog-standardization/public-before.json','utf8'));
      const products=[];for(const offset of [0,100])products.push(...(await(await context.request.get(`${base}/api/v1/store/products?limit=100&offset=${offset}`)).json()).items);
      assert.equal(products.length,baseline.length);
      for(const item of products){const old=baseline.find(p=>p.id===item.id);assert(old);for(const key of ['sku','barcode','name','name_vi','brand','package','image_url','sale_vnd','available','can_order'])assert.equal(item[key],old[key],key)}
      await page.setViewportSize({width:390,height:896});await page.goto(base+'/#/store',{waitUntil:'domcontentloaded'});await page.locator('.retail-card').first().waitFor();await fits();
      const p=products.find(p=>p.can_order);await page.getByRole('searchbox',{name:'Sản phẩm',exact:true}).fill(p.barcode || p.sku);await page.getByRole('button',{name:'Tìm kiếm',exact:true}).click();
      await page.waitForFunction(()=>document.querySelectorAll('.retail-card').length===1);await page.locator('.retail-card > a').click();
      await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).click();await page.goto(base+'/#/store/cart',{waitUntil:'domcontentloaded'});await page.locator('.retail-cart-line').waitFor();await fits();await capture('storefront-cart-390');
    });
    await check('no-business-write-or-browser-errors',async()=>{assert.deepEqual(writes.filter(p=>p!=='/api/v1/store/staff/login'),[]);assert.deepEqual(errors,[])});
  }
}finally{
  fs.writeFileSync(`${out}/results.json`,JSON.stringify({checks,errors,writes,sourceGaps,before},null,2));await browser.close();
}
console.log(JSON.stringify({passed:checks.filter(c=>c.status==='PASS').length,failed:checks.filter(c=>c.status==='FAIL').length,errors:errors.length,businessWrites:writes.filter(p=>p!=='/api/v1/store/staff/login').length}));
if(checks.some(c=>c.status==='FAIL'))process.exitCode=1;
