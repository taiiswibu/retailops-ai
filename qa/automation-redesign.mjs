// DEMO reads only; all report mutations and fault responses require explicit TEST identity.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';

const test=process.argv.includes('--test'),base=test?'http://127.0.0.1:4181':'http://127.0.0.1:4180';
const out=process.env.QA_AUTOMATION_OUTPUT||`output/playwright/automation-${test?'test':'demo'}`;
fs.mkdirSync(out,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true});
const context=await browser.newContext({viewport:{width:1440,height:1000},locale:'vi-VN',extraHTTPHeaders:{'X-RetailOps-Action':'store'}});
const page=await context.newPage();page.setDefaultTimeout(15000);
const checks=[],errors=[],writes=[],serviceWriteRequests=[];
let injected=false;
page.on('pageerror',()=>errors.push('pageerror'));
page.on('response',r=>{if(r.url().startsWith(base+'/api/')&&r.status()>=500&&!injected)errors.push(`HTTP${r.status()} ${new URL(r.url()).pathname}`)});
page.on('request',r=>{if(r.url().startsWith(base+'/api/')&&!['GET','HEAD','OPTIONS'].includes(r.method()))writes.push(new URL(r.url()).pathname)});
async function check(name,fn){if(process.env.QA_CASE&&!new RegExp(process.env.QA_CASE).test(name))return;console.log(`CHECK ${name}`);try{await fn();checks.push({name,status:'PASS'})}catch(e){checks.push({name,status:'FAIL',reason:e.name,detail:e.message.replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/ig,'[masked]').slice(-800)})}}
async function go(route){await page.goto(base+'/#/admin/'+route,{waitUntil:'domcontentloaded'});await page.locator('#admin-main h1').waitFor();await page.waitForTimeout(250)}
async function settled(){await page.waitForFunction(()=>!document.querySelector('#admin-main .ds-skeleton')&&!document.querySelector('#admin-main')?.textContent.includes('Đang tải kết quả…'))}
async function fits(){await settled();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Page overflow')}
async function capture(name){await settled();await page.screenshot({path:`${out}/${name}.png`,fullPage:name.startsWith('agents-'),mask:[page.locator('input[type=password],[name=username]'),page.locator('td').filter({hasText:/@/})],animations:'disabled'})}
async function getReport(id){const r=await context.request.get(`${base}/api/v1/store/staff/reports/${id}`);assert.equal(r.status(),200);return r.json()}
async function post(path,data,headers={}){serviceWriteRequests.push(path);return context.request.post(base+path,{data,headers})}
try{
  const mode=await(await context.request.get(base+'/api/v1/store/status')).json();
  assert(test?mode.test_environment&&!mode.demo&&mode.database===(process.env.QA_STOREFRONT_DATABASE||'retailops_test_storefront_v2_automation_20261209_a'):mode.demo&&mode.database==='retailops_demo');
  if(test)await context.addCookies([{name:'retailops_staff_session',value:'fixture-admin-session',domain:'127.0.0.1',path:'/'}]);
  await page.goto(base+'/#/admin',{waitUntil:'domcontentloaded'});
  if(!test){
    const password=execFileSync('pwsh.exe',['-NoProfile','-Command','(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim();
    await page.locator('[name=username]').fill('demo-admin');await page.locator('[name=password]').fill(password);await page.getByRole('button',{name:'Vào quản trị',exact:true}).click();
  }
  await page.locator('.admin-shell').waitFor();
  await check('six-business-agent-goals',async()=>{
    await go('agents');await page.locator('.automation-task').first().waitFor();
    assert.deepEqual(await page.locator('.automation-task h2').allTextContents(),['Sales Agent','Admin / Inventory Agent','AI Operations Agent','Shopping Assistant','Browser QA','Incident']);
    assert.equal(await page.locator('.automation-task').count(),6);await capture('agents-1440');
  });
  await check('approval-list-filter-scope-and-evidence',async()=>{
    await go('approvals');await page.getByText('Tối đa 20 báo cáo gần nhất từ API; bộ lọc chỉ trong tập này.').waitFor();
    const rows=await(await context.request.get(base+'/api/v1/store/staff/reports')).json();
    if(rows.length){await page.locator('.approval-list button').first().click();await page.locator('.report-result-heading').waitFor();assert((await page.locator('.approval-evidence').boundingBox()).y<(await page.locator('.admin-actions').last().boundingBox()).y);await capture('approval-1440')}
    await page.getByRole('textbox',{name:'Tìm báo cáo',exact:true}).fill('NO-MATCH-AUTOMATION-V2');await page.getByText('Không có báo cáo phù hợp.',{exact:false}).waitFor();
  });
  await check('one-master-workflow-real-link',async()=>{
    await go('workflows');const link=page.getByRole('link',{name:'Mở n8n',exact:true});await link.waitFor();assert((await link.getAttribute('href')).endsWith('/workflow/RetailOpsDay3Master'));assert.equal(await page.locator('.workflow-stages li').count(),7);await capture('workflows-1440');
  });
  await check('monitoring-separate-scopes-and-progressive-disclosure',async()=>{
    await go('system');await page.getByText('Quota, retry và công cụ',{exact:true}).waitFor();
    await page.getByText('Shopping Assistant · provider, token và độ trễ',{exact:true}).click();await page.getByRole('heading',{name:'Shopping Assistant · số đo runtime',exact:true}).waitFor();await capture('monitoring-1440');
  });
  await check('run-history-detail-preserves-id-and-measurement-scope',async()=>{
    await go('runs');const runs=await(await context.request.get(base+'/api/v1/store/staff/runs?limit=20')).json();
    if(runs.items.length){await page.locator('.admin-table button').first().click();const dialog=page.getByRole('dialog',{name:'Chi tiết lần chạy'});await dialog.waitFor();assert(await dialog.locator('code').count()>0);await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'})}
  });
  for(const width of [320,390,768,1440])await check(`responsive-${width}`,async()=>{
    await page.setViewportSize({width,height:896});for(const route of ['agents','approvals','workflows','qa','system']){await go(route);await fits();if(width===390){await capture(`${route}-390`);if(route==='approvals'&&await page.locator('.approval-list button').count()){await page.locator('.approval-list button').first().click();await page.locator('.report-result-heading').waitFor();await fits();await capture('approval-detail-390')}}}
    await go('agents');await page.locator('.automation-task').first().waitFor();await capture(`agents-${width}`);
  });
  if(test){
    await page.setViewportSize({width:1440,height:1000});
    await check('TEST-edit-submit-reject-approve-mock-delivery-and-stale-version',async()=>{
      await go('approvals');const previous=(await(await context.request.get(base+'/api/v1/store/staff/reports')).json()).map(r=>r.id);
      await Promise.all([page.waitForResponse(r=>r.url().endsWith('/staff/agents/sales/run')&&r.request().method()==='POST'),page.getByRole('button',{name:'Tạo nháp Sales retail',exact:true}).click()]);
      let reports=await(await context.request.get(base+'/api/v1/store/staff/reports')).json();const id=reports.find(r=>!previous.includes(r.id)).id;
      await page.locator(`.approval-list button[data-report-id="${id}"]`).click();
      await page.locator('.report-result-heading').waitFor();
      let report=await getReport(id);assert.equal(report.state,'draft');
      const content=page.getByRole('textbox',{name:'Nội dung điều chỉnh',exact:true});await content.fill(report.content+'\nTEST: quản lý xác nhận phạm vi mô phỏng.');await page.getByRole('button',{name:'Lưu phiên bản mới',exact:true}).click();
      await page.getByRole('heading',{name:'Kết quả báo cáo · Phiên bản 2',exact:true}).waitFor();report=await getReport(id);assert.equal(report.version,2);
      await page.getByRole('button',{name:'Trình duyệt',exact:true}).click();await page.getByRole('button',{name:'Duyệt phiên bản 2',exact:true}).waitFor();
      await page.getByRole('textbox',{name:'Lý do từ chối',exact:true}).fill('TEST yêu cầu kiểm lại nguồn');await page.getByRole('button',{name:'Từ chối',exact:true}).click();await page.getByRole('button',{name:'Trình duyệt',exact:true}).waitFor();
      assert.equal((await getReport(id)).state,'rejected');await page.getByRole('button',{name:'Trình duyệt',exact:true}).click();await page.getByRole('button',{name:'Duyệt phiên bản 2',exact:true}).click();
      await page.getByRole('button',{name:'Xếp hàng gửi mô phỏng qua n8n',exact:true}).waitFor();report=await getReport(id);assert.equal(report.state,'approved');assert(report.delivery_digest);
      const stale=await post(`/api/v1/store/staff/reports/${id}/review/approve`,{version:1});assert.equal(stale.status(),409);
      // The real n8n DEMO workflow targets DEMO, so dispatch must be intercepted only in TEST.
      // Test delivery itself uses the existing mock service contract below, never the DEMO webhook.
      const denied=await post(`/api/v1/store/staff/reports/${id}/review/send`,{version:1});assert.equal(denied.status(),409);
      await capture('TEST-approved-version2');
      page.once('dialog',dialog=>dialog.accept());await page.getByRole('button',{name:'Xếp hàng gửi mô phỏng qua n8n',exact:true}).click();
      await page.getByRole('status').filter({hasText:'Đã hoàn tất yêu cầu.'}).waitFor();
      report=await getReport(id);assert.equal(report.delivery[0].state,'queued');
      const payload={report_id:id,version:2,digest:report.delivery_digest,execution_id:'9000001'};
      const delivered=await post('/api/v1/store/service/reporting/delivery',payload,{Authorization:'Bearer fixture-service'});assert.equal(delivered.status(),200);assert.equal((await delivered.json()).state,'sent');
      const deliveredReport=await getReport(id);
      const replay=await post('/api/v1/store/service/reporting/delivery',payload,{Authorization:'Bearer fixture-service'});assert.equal(replay.status(),200);assert.equal((await replay.json()).replay,true);
      report=await getReport(id);assert.equal(report.delivery_mode,'mock');assert(report.parts.every(p=>p.state==='sent'));
      assert.deepEqual(report.parts,deliveredReport.parts);assert.deepEqual(report.audit,deliveredReport.audit);
      fs.writeFileSync(`${out}/approved-report.json`,JSON.stringify({id,version:report.version,digest:report.delivery_digest,state:report.state},null,2));
    });
  }
  await check('no-unexpected-errors-and-DEMO-read-only',async()=>{assert.deepEqual(errors,[]);if(!test)assert.deepEqual(writes.filter(p=>p!=='/api/v1/store/staff/login'),[])});
}finally{fs.writeFileSync(`${out}/results.json`,JSON.stringify({checks,errors,writes,serviceWriteRequests,environment:test?'TEST':'DEMO'},null,2));await browser.close()}
console.log(JSON.stringify({passed:checks.filter(c=>c.status==='PASS').length,failed:checks.filter(c=>c.status==='FAIL').length,errors:errors.length,uiWriteRequests:writes.filter(p=>p!=='/api/v1/store/staff/login').length,serviceWriteRequests:serviceWriteRequests.length}));if(checks.some(c=>c.status==='FAIL'))process.exitCode=1;
