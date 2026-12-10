// UCI historical BI is read-only, staff-gated and separate from VND operations.
import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'

const base='http://127.0.0.1:4180',out='output/playwright/release-v2-history'
fs.mkdirSync(out,{recursive:true})
const browser=await chromium.launch({channel:'msedge',headless:true})
const context=await browser.newContext({viewport:{width:1440,height:1000},locale:'vi-VN'})
const page=await context.newPage();page.setDefaultTimeout(20000)
const result={checks:[],errors:[],writes:[]}
page.on('pageerror',error=>result.errors.push(error.name))
page.on('response',response=>{if(response.url().startsWith(base+'/api/')&&response.status()>=500)result.errors.push(`HTTP${response.status()} ${new URL(response.url()).pathname}`)})
page.on('request',request=>{if(request.url().startsWith(base+'/api/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))result.writes.push(new URL(request.url()).pathname)})
try {
  await page.goto(base+'/#/admin/history?view=sales',{waitUntil:'domcontentloaded'})
  const password=execFileSync('pwsh.exe',['-NoProfile','-Command','(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim()
  await page.locator('[name=username]').fill('demo-admin');await page.locator('[name=password]').fill(password)
  await page.getByRole('button',{name:'Vào quản trị',exact:true}).click()
  await page.locator('.admin-shell').waitFor()
  assert.equal((await context.request.get(base+'/api/v1/data/snapshot')).status(),404)
  const response=await context.request.get(base+'/api/v1/store/staff/historical/data/snapshot')
  assert.equal(response.status(),200)
  const snapshot=await response.json();assert.equal(snapshot.currency,'GBP');assert.equal(snapshot.mode,'historical')
  result.checks.push('staff historical snapshot is UCI GBP; legacy path remains closed')
  const routes={sales:'sales/kpis',customers:'customers/segments',forecast:'ml/forecast',quality:'data/quality'}
  for(const [view,endpoint] of Object.entries(routes)) {
    await page.goto(`${base}/#/admin/history?view=${view}`,{waitUntil:'domcontentloaded'})
    await page.locator('.admin-meta').filter({hasText:'GBP'}).waitFor()
    assert.equal(await page.getByText('Ngày giờ không hợp lệ').count(),0)
    await page.locator('.data-mode').filter({hasText:'UCI · GBP'}).waitFor()
    await page.waitForFunction(()=>!document.querySelector('#admin-main')?.innerText.includes('Đang tải'))
    assert.equal(await page.getByRole('heading',{name:'Chưa truy cập được nguồn lịch sử'}).count(),0)
    assert.equal(await page.locator('#admin-main [role=alert]').count(),0)
    const data=await context.request.get(`${base}/api/v1/store/staff/historical/${endpoint}`)
    assert.equal(data.status(),200,`${endpoint}: HTTP ${data.status()}`)
    const payload=await data.json()
    if(payload.snapshot) assert.equal(payload.snapshot.source_sha256,snapshot.source_sha256)
    if(payload.source_sha256)assert.equal(payload.source_sha256,snapshot.source_sha256)
    await page.screenshot({path:`${out}/${view}-1440.png`,maskColor:'#dbe3ec'})
    await page.setViewportSize({width:390,height:844})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${view}: mobile overflow`)
    await page.screenshot({path:`${out}/${view}-390.png`,maskColor:'#dbe3ec'})
    await page.setViewportSize({width:1440,height:1000})
    result.checks.push(`${view} renders real historical source on desktop/mobile`)
  }
  const guest=await browser.newContext()
  assert.equal((await guest.request.get(base+'/api/v1/store/staff/historical/data/snapshot')).status(),401)
  await guest.close();result.checks.push('guest cannot access UCI reports')
  assert.deepEqual(result.errors,[])
  assert.deepEqual(result.writes.filter(x=>x!=='/api/v1/store/staff/login'),[])
  result.status='PASS';result.snapshot_sha_prefix=snapshot.source_sha256.slice(0,12)
} catch(error) {result.status='FAIL';result.code=error.name;result.stage=String(error.message).slice(0,300)}
finally {await browser.close();fs.writeFileSync(`${out}/results.json`,JSON.stringify(result,null,2));console.log(JSON.stringify(result))}
if(result.status!=='PASS')process.exitCode=1
