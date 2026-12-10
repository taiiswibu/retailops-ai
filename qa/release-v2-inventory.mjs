// Real manager browser flow; every mutation is confined to the named TEST DB.
import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import fs from 'node:fs'

const base = 'http://127.0.0.1:4181'
const database = 'retailops_test_storefront_v2_release_uat_a'
const out = 'output/playwright/release-v2-inventory'
fs.mkdirSync(out,{recursive:true})
const browser = await chromium.launch({channel:'msedge',headless:true})
const context = await browser.newContext({viewport:{width:1440,height:1000},extraHTTPHeaders:{'X-RetailOps-Action':'store'}})
const page = await context.newPage(); page.setDefaultTimeout(15000)
const result = {environment:'TEST',checks:[],errors:[],writes:[]}
page.on('pageerror',error=>result.errors.push(error.name))
page.on('request',request=>{if(request.url().startsWith(base+'/api/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))result.writes.push(new URL(request.url()).pathname)})
const code = `TESTV2${Date.now()}`
async function go(route) {await page.goto(`${base}/#/admin/${route}`,{waitUntil:'domcontentloaded'}); await page.locator('.admin-shell').waitFor()}
async function responseFor(part,action,method='POST') {const pending=page.waitForResponse(r=>r.url().includes(part)&&r.request().method()===method);await action();const response=await pending;assert([200,201].includes(response.status()),`${part}: HTTP ${response.status()}`);return response.json()}
try {
  const mode=await(await context.request.get(base+'/api/v1/store/status')).json()
  assert.equal(mode.environment,'TEST');assert.equal(mode.database,database)
  await page.goto(`${base}/#/admin/suppliers`,{waitUntil:'domcontentloaded'})
  await page.locator('input[name=username]').fill('manager')
  await page.locator('input[name=password]').fill('staff-fixture-password')
  await page.getByRole('button',{name:'Vào quản trị'}).click()
  await page.locator('.admin-shell').waitFor()
  await page.locator('input[name=code]').fill(code)
  await page.locator('input[name=name]').fill('TEST Nhà cung cấp V2')
  const supplier=await responseFor('/staff/inventory/suppliers',()=>page.getByRole('button',{name:'Lưu nhà cung cấp'}).click())
  result.checks.push('manager creates TEST supplier')
  await page.getByLabel('Tìm mã hoặc tên').fill(code)
  await page.locator('table button').filter({hasText:'Mở'}).first().click()
  await page.getByRole('heading',{name:`Chi tiết ${code}`}).waitFor()
  const product=(await(await context.request.get(base+'/api/v1/store/products?limit=10')).json()).items.find(p=>p.sku.startsWith('TEST-'))
  assert(product)
  await page.getByRole('combobox',{name:'Chọn sản phẩm'}).selectOption(product.id)
  await page.locator('input[name=evidence]').fill('TEST supplier relation verified in isolated fixture')
  await responseFor(`/staff/inventory/suppliers/${supplier.id}/products`,()=>page.getByRole('button',{name:'Xác nhận liên kết SKU'}).click())
  result.checks.push('manager links verified TEST SKU to supplier')
  await go('settings')
  await page.getByRole('combobox',{name:'Chọn sản phẩm'}).selectOption(product.id)
  await page.locator('input[name=evidence]').fill('TEST manager confirmed expiry policy for synthetic SKU')
  await responseFor(`/staff/inventory/products/${product.id}/policy`,()=>page.getByRole('button',{name:'Lưu chính sách SKU'}).click(),'PUT')
  result.checks.push('manager confirms TEST SKU expiry policy before goods receipt')
  await go('purchases')
  await page.getByRole('combobox',{name:'Chọn sản phẩm'}).selectOption(product.id)
  await page.locator('input[name=code]').fill(code)
  await page.getByLabel('Tìm nhà cung cấp để đặt hàng').fill(code)
  await page.getByRole('combobox',{name:'Nhà cung cấp',exact:true}).selectOption(supplier.id)
  await page.locator('input[name=document]').fill('TEST purchase agreement')
  await page.getByRole('spinbutton',{name:`Số lượng ${product.sku}`}).fill('3')
  await page.getByRole('spinbutton',{name:`Giá nhập ${product.sku}`}).fill('9000')
  const purchase=await responseFor('/staff/inventory/purchases',()=>page.getByRole('button',{name:'Lưu đơn nháp'}).click())
  result.checks.push('manager creates TEST purchase draft')
  await page.getByLabel('Tìm đơn hoặc nhà cung cấp').fill(code)
  await page.locator('table button').filter({hasText:'Mở'}).first().click()
  await page.getByRole('dialog').waitFor()
  await responseFor(`/purchases/${purchase.id}/actions/submit`,()=>page.getByRole('button',{name:'Trình duyệt'}).click())
  await responseFor(`/purchases/${purchase.id}/actions/approve`,()=>page.getByRole('button',{name:'Duyệt đơn nhập'}).click())
  result.checks.push('manager submits and approves versioned TEST purchase')
  await page.getByRole('textbox',{name:'Chứng từ nhận hàng'}).fill('TEST receipt V2')
  await page.getByRole('spinbutton',{name:'Số lượng nhận'}).fill('3')
  await page.getByRole('spinbutton',{name:'Chấp nhận'}).fill('3')
  await page.getByRole('spinbutton',{name:'Từ chối'}).fill('0')
  await page.getByRole('textbox',{name:'Mã lô nhà cung cấp'}).fill(code)
  await responseFor(`/purchases/${purchase.id}/receipts`,()=>page.getByRole('button',{name:'Xác nhận nhận hàng'}).click())
  const detail=await(await context.request.get(`${base}/api/v1/store/staff/inventory/purchases/${purchase.id}`)).json()
  assert.equal(detail.status,'received');assert.equal(detail.receipts.length,1)
  result.checks.push('manager receives three TEST units into audited stock ledger')
  await page.screenshot({path:`${out}/purchase-test.png`,mask:[page.locator('input[name=contact],input[name=address],input[name=tax_code]')],maskColor:'#dbe3ec'})
  await go('movements');await page.locator('table').first().waitFor()
  assert((await page.locator('table').first().innerText()).includes(product.sku))
  result.checks.push('manager sees stock movement in Backoffice')
  assert.deepEqual(result.errors,[])
  result.status='PASS'
} catch(error) {result.status='FAIL';result.code=error.name;result.stage=String(error.message).slice(0,300)}
finally {await browser.close();fs.writeFileSync(`${out}/results.json`,JSON.stringify(result,null,2));console.log(JSON.stringify(result))}
if(result.status!=='PASS')process.exitCode=1
