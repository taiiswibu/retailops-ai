// Real browser release evidence; use existing local Edge and no browser traces.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';

const base = 'http://127.0.0.1:4180';
const out = 'output/playwright/release';
fs.mkdirSync(out, {recursive:true});
const expected = execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',windowsHide:true}).trim();
const browser = await chromium.launch({channel:'msedge',headless:true});
const context = await browser.newContext({viewport:{width:1440,height:1000},extraHTTPHeaders:{'X-RetailOps-Action':'store'}});
const page = await context.newPage();
page.setDefaultTimeout(15000);
const results = [], errors = [];
let current = '', stage = '';
page.on('pageerror',()=>errors.push({page:current,kind:'pageerror'}));
page.on('response',r=>{if(r.url().startsWith(base)&&r.status()>=500) errors.push({page:current,kind:'http',status:r.status()});});
async function capture(name) {
  await page.locator('body').evaluate(async()=>{
    await Promise.all([...document.images].filter(i=>i.loading!=='lazy'||i.getBoundingClientRect().top<innerHeight)
      .map(i=>i.complete?Promise.resolve():new Promise(resolve=>{i.addEventListener('load',resolve,{once:true});i.addEventListener('error',resolve,{once:true});setTimeout(resolve,5000);}))); 
  });
  const options={mask:[page.locator('input[type=password],[name=email],[name=username],[name=recipient],[name=phone],[name=address_line],[name=locality],.admin-user'),
    page.locator('td').filter({hasText:/@|09[0-9]{8}/}),
    ...(name==='orders'?[page.locator('table tbody td:nth-child(3)')]:[])],maskColor:'#dbe3ec'};
  if(name==='qa-incident') await page.getByRole('heading',{name:'Browser QA và Incident',exact:true}).locator('xpath=ancestor::section[1]').screenshot({path:`${out}/${name}.png`,...options});
  else await page.screenshot({path:`${out}/${name}.png`,...options});
}
async function check(name, fn) {
  current=name;
  try { await fn(); results.push({name,status:'PASS'}); }
  catch(e) { results.push({name,status:'FAIL',code:e.name,stage}); }
}
try {
  const status = await (await context.request.get(base+'/api/v1/store/status')).json();
  assert.equal(status.revision,expected); assert.equal(status.environment,'DEMO');
  const products = (await(await context.request.get(base+'/api/v1/store/products?limit=100')).json()).items;
  const product = products.find(p=>p.can_order);
  await check('storefront',async()=>{
    await page.goto(base+'/#/store'); await page.locator('.retail-card').first().waitFor(); await capture('storefront');
  });
  await check('product',async()=>{
    await page.goto(base+'/#/store/products/'+product.id);
    await page.getByRole('button',{name:'Thêm vào giỏ',exact:true}).click(); await capture('product');
  });
  await check('checkout',async()=>{
    await page.goto(base+'/#/store/cart');
    await page.getByRole('heading',{name:'Giỏ hàng và xác nhận đơn',exact:true}).waitFor();
    assert.equal(await page.locator('.retail-cart-line').count(),1); await capture('checkout');
  });
  await check('chatbot',async()=>{
    await page.goto(base+'/#/store'); await page.getByRole('button',{name:'Hỏi trợ lý',exact:true}).click();
    await page.locator('[name=question]').fill('Thanh toán COD như thế nào?');
    const pending=page.waitForResponse(r=>r.url().endsWith('/store/support')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'Gửi',exact:true}).click(); assert.equal((await pending).status(),200);
    await page.locator('.shopping-answer').waitFor(); await capture('chatbot');
  });
  await page.goto(base+'/#/admin');
  const password=execFileSync('pwsh.exe',['-NoProfile','-Command',
    '(Import-Clixml -LiteralPath $env:QA_STAFF_CREDENTIAL).GetNetworkCredential().Password'],{encoding:'utf8',windowsHide:true}).trim();
  await page.locator('[name=username]').fill('demo-admin'); await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'Vào quản trị',exact:true}).click(); await page.locator('.admin-shell').waitFor();
  // Derive routes from the shipped navigation to avoid an incomplete manual list.
  const source=fs.readFileSync('frontend/src/AdminPortal.tsx','utf8');
  const routes=[...source.slice(source.indexOf('const groups ='),source.indexOf('const primaryPages')).matchAll(/\["([a-z-]+)",/g)].map(m=>m[1]);
  for(const route of routes) await check('admin-'+route,async()=>{
    stage='navigation';
    // A changed query forces document navigation; hash-only goto can reuse stale load state.
    await page.goto(base+'/?release='+route+'#/admin/'+route);
    stage='heading'; await page.locator('main h1').waitFor();
    stage='data-ready';
    await page.waitForFunction(()=>document.querySelector('main') && !document.querySelector('main').innerText.includes('Đang tải'));
    stage='content'; assert(await page.locator('main h1,main h2').count()>0);
    assert.equal(await page.locator('main [role=alert]').count(),0);
    if(['dashboard','orders','agents','approvals','workflows','sources'].includes(route)) await capture(route);
    stage='resize'; await page.setViewportSize({width:390,height:844});
    stage='mobile-overflow';
    await page.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth,{},{timeout:3000});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    await page.setViewportSize({width:1440,height:1000});
  });
  await check('qa-incident-panel',async()=>{
    await page.goto(base+'/#/admin/agents'); await page.getByRole('heading',{name:'Browser QA và Incident',exact:true}).waitFor();
    await page.getByRole('heading',{name:'Browser QA và Incident',exact:true}).scrollIntoViewIfNeeded(); await capture('qa-incident');
    const q=await(await context.request.get(base+'/api/v1/store/staff/quality/operations')).json();
    assert.equal(q.openclaw.status,'PASS');assert.equal(q.n8n.status,'PASS');
  });
  await page.goto('http://127.0.0.1:5683/workflow/RetailOpsDay3Master');
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor(); await capture('n8n-signin');
  results.push({name:'n8n-canvas',status:'BLOCKED',code:'owner_login_required'});
  await page.goto('http://127.0.0.1:18789/',{waitUntil:'domcontentloaded'}); await page.locator('body').waitFor(); await capture('openclaw');
  results.push({name:'openclaw-control-ui',status:'BLOCKED',code:'gateway_token_not_entered_in_browser'});
} finally {
  await browser.close();
  fs.writeFileSync(out+'/pages.json',JSON.stringify({revision:expected,results,errors,business_mutations:0},null,2));
  console.log(JSON.stringify({results,errors}));
}
if(results.some(r=>r.status==='FAIL')||errors.length) process.exitCode=1;
