import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const workflow=JSON.parse(fs.readFileSync(new URL('../workflows/MASTER.json',import.meta.url),'utf8'));
const code=name=>workflow.nodes.find(n=>n.name===name).parameters.jsCode;
const run=(name,globals)=>JSON.parse(JSON.stringify(new vm.Script('(()=>{'+code(name)+'})()').runInNewContext(globals,{timeout:100})));
const route=input=>run('Reporting agents',{$input:{first:()=>({json:input})},$execution:{id:'46'}});
test('manual reporting retains three agents and rejects scope overrides',()=>{
  assert.deepEqual(route({body:{}}).map(i=>i.json.agent),['sales','admin','ai-ops']);
  assert.throws(()=>route({body:{scheduled_agent:'sales'}}));
});
test('scheduled fixed scope creates one daily draft',()=>{
  for(const [name,agent] of [['Scheduled stock scope','admin'],['Scheduled Sales scope','sales'],['Scheduled AI Ops scope','ai-ops']]){
    const scoped=run(name,{$now:{setZone:zone=>{assert.equal(zone,'Asia/Ho_Chi_Minh');return {toISODate:()=> '2026-12-13'}}}});
    assert.deepEqual(route(scoped[0].json),[{json:{agent,start:'2026-12-13',end:'2026-12-13',execution_id:'46'}}]);
  }
  assert.throws(()=>route({scheduled_agent:'other',scheduled_date:'2026-12-13'}));
});
test('receipt enforces the selected agents',()=>{
  const input=[{json:{evidence:{agent:'sales'},report_id:'id'}}];
  const globals={$input:{all:()=>input},$execution:{id:'46'},$:()=>({all:()=>[{json:{agent:'sales'}}]})};
  assert.equal(run('Three drafts awaiting approval',globals)[0].json.reports.length,1);
  assert.throws(()=>run('Three drafts awaiting approval',{...globals,$:()=>({all:()=>[{json:{agent:'admin'}}]})}));
});
test('health shows review instead of inventing PASS',()=>{
  const result=run('Scheduled health receipt',{$input:{first:()=>({json:{environment:'LIVE',api:{status:'PASS'},frontend:{status:'BLOCKED'},database_ok:true}})},$execution:{id:'46'}});
  assert.equal(result[0].json.status,'REVIEW');
  assert.equal(result[0].json.delivery,'not_sent');
});
