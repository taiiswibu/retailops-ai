// Browser writes only to the explicit isolated TEST environment.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const base=process.env.RETAILOPS_READINESS_BASE || 'http://127.0.0.1:4182';
const out=process.env.RETAILOPS_READINESS_OUTPUT || 'output/playwright/readiness';
const database=process.env.RETAILOPS_READINESS_DATABASE || 'retailops_test_readiness_browser_a';
assert(['http://127.0.0.1:4181','http://127.0.0.1:4182'].includes(base));
assert(database.startsWith('retailops_test_'));
assert(out.replaceAll('\\','/').startsWith('output/playwright/'));
const fixture=JSON.parse(fs.readFileSync(`${out}/fixture.json`,'utf8'));
const browser=await chromium.launch({channel:'msedge',headless:true});
const context=await browser.newContext({viewport:{width:1440,height:1000},extraHTTPHeaders:{'X-RetailOps-Action':'store'}});
const page=await context.newPage();page.setDefaultTimeout(15000);
const result={environment:'TEST',checks:[],errors:[]};
page.on('pageerror',e=>result.errors.push(e.name));
async function api(path,body){const r=await context.request.post(base+'/api/v1/store/'+path,{data:body});assert([200,201].includes(r.status()),`${path}: ${r.status()}`);return r.json();}
async function response(path,action){const pending=page.waitForResponse(r=>r.url().includes(path)&&r.request().method()==='POST');await action();const r=await pending;assert([200,201].includes(r.status()),`${path}: ${r.status()}`);return r.json();}
try {
  const status=await(await context.request.get(base+'/api/v1/store/status')).json();
  assert.equal(status.environment,'TEST');assert.equal(status.database,database);
  await page.goto(base+'/#/admin/catalog');
  await page.locator('input[name=username]').fill('admin');await page.locator('input[name=password]').fill('staff-fixture-password');
  await page.getByRole('button',{name:'Vào quản trị'}).click();await page.locator('.admin-shell').waitFor();
  const suffix=Date.now();
  await api('staff/import',{source:{name:'TEST readiness',url:'https://supplier.example/readiness',license:'Synthetic TEST',evidence:'TEST isolated only'},items:[{
    sku:`CSV-PRICE-${suffix}`,name:'TEST drink',name_vi:'TEST đồ uống',package:'250 ml',brand:'TEST',category:['TEST'],reference_vnd:11000,
    reference_url:'https://supplier.example/readiness',price_observed_on:'2026-12-11'}]});
  const unpriced=(await(await context.request.get(base+`/api/v1/store/staff/products?q=CSV-PRICE-${suffix}`)).json()).items[0];
  await api(`staff/products/${unpriced.id}/publish`,{version:1,evidence:'TEST published fixture'});
  let po=await api('staff/inventory/purchases',{code:`CSV-PO-${suffix}`,supplier_id:fixture.purchase.supplier_id,document:'TEST PO agreement',items:[{product_id:fixture.product,ordered:10,unit_cost_vnd:10000}]});
  for(const action of ['submit','approve'])po=await api(`staff/inventory/purchases/${po.id}/actions/${action}`,{version:po.version});
  await page.reload();await page.locator('.admin-shell').waitFor();
  await page.getByLabel('Tìm tên hoặc mã',{exact:true}).fill(`CSV-PRICE-${suffix}`);
  await page.getByLabel('Có giá tham chiếu, chờ duyệt giá bán').check();await page.getByRole('button',{name:'Lọc',exact:true}).click();
  await page.getByRole('button',{name:'Chọn 1 giá tham chiếu trên trang'}).click();
  await page.getByRole('button',{name:'Điền giá tham chiếu vào bản nháp để chỉnh sửa'}).click();
  await page.getByLabel('Bằng chứng duyệt chung').fill('TEST approved price document');await page.getByLabel('Lý do duyệt giá').fill('TEST manager choice');
  await page.getByRole('button',{name:'Xem trước 1 giá bán'}).click();
  await page.getByRole('region',{name:'Xem trước lô giá bán'}).waitFor();
  await page.screenshot({path:`${out}/price-preview-desktop.png`});
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('region',{name:'Xem trước lô giá bán'}).scrollIntoViewIfNeeded();
  await page.screenshot({path:`${out}/price-preview-mobile.png`});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.setViewportSize({width:1440,height:1000});
  const price=await response('/staff/prices/bulk',()=>page.getByRole('button',{name:'Xác nhận duyệt 1 giá bán'}).click());
  assert.equal(price.approved,1);await page.getByText('Đã duyệt 1 giá; 0 giá replay. Lô đã được ghi nhận.').waitFor();
  result.checks.push('Admin reviews whole price batch before publication; result counts shown');
  await page.goto(base+'/#/admin/purchases');await page.locator('.admin-shell').waitFor();
  await page.getByLabel('Tìm đơn hoặc nhà cung cấp').fill(po.code);
  await page.locator('table button').filter({hasText:'Mở'}).first().click();await page.getByRole('dialog').waitFor();
  await page.getByText('Nhập phiếu nhận từ CSV',{exact:true}).click();
  await page.getByLabel('Chứng từ cho tệp CSV').fill(`TEST browser CSV receipt ${suffix}`);
  const expiry=new Date(Date.now()+30*86400000).toISOString().slice(0,10);
  const csv=`sku,barcode,stock_unit,received,accepted,rejected,supplier_lot,manufactured_on,expires_on,unit_cost_vnd\nTEST-001,8076809513739,pack,3,3,0,TEST-BROWSER-LOT,,${expiry},10000\n`;
  await page.getByLabel('Tệp CSV UTF-8').setInputFiles({name:'receipt.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  const preview=await response('/receipt-import/preview',()=>page.getByRole('button',{name:'Xem trước phiếu CSV'}).click());
  assert(preview.valid);await page.getByRole('region',{name:'Kết quả kiểm tra CSV'}).waitFor();
  await page.screenshot({path:`${out}/receipt-preview-desktop.png`});
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('region',{name:'Kết quả kiểm tra CSV'}).scrollIntoViewIfNeeded();
  await page.screenshot({path:`${out}/receipt-preview-mobile.png`});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const receipt=await response('/receipt-import/confirm',()=>page.getByRole('button',{name:'Xác nhận nhập 1 dòng đã kiểm tra'}).click());
  assert.equal(receipt.replayed,false);result.checks.push('CSV preview and atomic receipt through PO/lot/movement on desktop/mobile');
  await page.goto(base+`/#/store/products/${fixture.product}`);
  await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).click();
  await page.goto(base+'/#/store/cart');await page.getByRole('heading',{name:'Giỏ hàng',exact:true}).waitFor();
  assert.equal(await page.locator('.retail-cart-line').count(),1);result.checks.push('Received TEST product becomes buyable and enters browser cart');
  await page.screenshot({path:`${out}/cart-mobile.png`});
  const registered=await api('register',{email:`readiness-${Date.now()}@example.invalid`,password:'readiness-test-password'});
  assert(registered.id);
  await page.reload();
  await page.getByLabel('Người nhận',{exact:true}).fill('TEST Người nhận');
  await page.getByLabel('Điện thoại',{exact:true}).fill('0900000000');
  await page.getByLabel('Địa chỉ',{exact:true}).fill('TEST đường nội bộ');
  await page.getByLabel('Tỉnh/thành, phường/xã').fill('TEST');
  await page.getByLabel('Tôi đã kiểm tra sản phẩm, số lượng, thông tin nhận và tiền hàng.').check();
  const request=page.waitForRequest(r=>r.url().endsWith('/store/orders')&&r.method()==='POST');
  const order=await response('/store/orders',()=>page.getByRole('button',{name:'Đặt hàng',exact:true}).click());
  const body=(await request).postDataJSON();
  assert.equal((await api('orders',body)).id,order.id);
  for(const action of ['confirmed','preparing','shipping','completed']){
    const current=await(await context.request.get(base+'/api/v1/store/orders/'+order.id)).json();
    await api(`staff/order-management/${order.id}/${action}`,{version:current.version,evidence:'TEST readiness lifecycle'});
  }
  result.checks.push('TEST COD checkout replay, reservation, confirmation, preparation, shipment, delivery');
  const current=await(await context.request.get(base+'/api/v1/store/orders/'+order.id)).json();
  assert.equal(current.payment_state,'unpaid');
  const payment={key:crypto.randomUUID(),version:current.version,amount_vnd:15000,reference:`TEST-COD-${suffix}`,evidence:'TEST mock cash receipt'};
  await api(`staff/payments/orders/${order.id}/cod`,payment);
  await api(`staff/payments/orders/${order.id}/cod`,payment);
  const paid=await(await context.request.get(base+'/api/v1/store/orders/'+order.id)).json();
  assert.equal(paid.payment_state,'paid');assert.equal(paid.payments.length,1);
  result.checks.push('COD receipt recorded once; completed order did not imply payment');
  const reconciliation=await(await context.request.get(base+'/api/v1/store/staff/inventory/reconciliation')).json();
  assert.deepEqual(reconciliation,[]);result.checks.push('Ledger reconciles after receipt and fulfillment');
  assert.deepEqual(result.errors,[]);
} catch(e) {result.failure={name:e.name,message:e.message.slice(0,500)};process.exitCode=1;}
finally {fs.writeFileSync(`${out}/browser-results.json`,JSON.stringify(result,null,2));console.log(JSON.stringify(result));await browser.close();}
