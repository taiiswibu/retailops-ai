// Acceptance of the simulated TEST incident only. Never sends or fixes production.
import {chromium} from 'playwright';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';

const first=JSON.parse(fs.readFileSync('output/playwright/openclaw/incident-drill-fail.json','utf8'));
assert.equal(first.result.simulated,true);assert.equal(first.result.environment,'TEST');
const reportId=first.incident.result.report_id;
const base='http://127.0.0.1:4180';
const browser=await chromium.launch({channel:'msedge',headless:true});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000},extraHTTPHeaders:{'X-RetailOps-Action':'store'}});
  await page.goto(base+'/#/admin/agents');
  const password=execFileSync('pwsh.exe',['-NoProfile','-Command',
    '(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim();
  await page.locator('[name=username]').fill('demo-admin');await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'Vào quản trị',exact:true}).click();
  await page.getByRole('heading',{name:'Browser QA và Incident',exact:true}).waitFor();
  await page.screenshot({path:'output/playwright/openclaw/agent-center.png',fullPage:true,
    mask:[page.locator('table, input, textarea, .admin-user')]});
  await page.getByRole('link',{name:'Mở Approval Center',exact:true}).click();
  await page.getByRole('row').filter({hasText:'TEST · Incident'}).first().getByRole('button').click();
  const path=base+'/api/v1/store/staff/reports/'+reportId;
  const detail=await(await page.request.get(path)).json();assert.equal(detail.version,1);assert.equal(detail.state,'draft');
  assert.equal(detail.versions[0].evidence.source_run_id,first.id);
  await page.getByRole('button',{name:'Trình duyệt',exact:true}).click();
  await page.getByRole('button',{name:'Phê duyệt',exact:true}).click();
  await page.getByRole('heading',{name:'Phiên bản 1 · approved',exact:true}).waitFor();
  const approved=await(await page.request.get(path)).json();assert.equal(approved.state,'approved');assert.equal(approved.version,1);
  await page.screenshot({path:'output/playwright/openclaw/incident-approved.png',fullPage:true,
    mask:[page.locator('table,input,textarea,.admin-user')]});
  const n8n=await browser.newPage();await n8n.goto('http://127.0.0.1:5683/workflow/RetailOpsDay3Master');
  await n8n.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  await n8n.screenshot({path:'output/playwright/openclaw/n8n-login-blocked.png',mask:[n8n.locator('input')]});
  fs.writeFileSync('output/playwright/openclaw/manager-review.json',JSON.stringify({report_id:reportId,version:1,state:approved.state,
    qa_run:first.id,actions:approved.audit.map(e=>e.action),canvas:'BLOCKED owner login; no SMTP; no reset performed'},null,2));
  console.log('TEST Incident v1 submitted and approved through existing UI; no delivery requested.');
} finally {await browser.close();}
