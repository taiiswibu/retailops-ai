import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const workflow=JSON.parse(fs.readFileSync(new URL('../workflows/MASTER.json',import.meta.url),'utf8'));
const code=workflow.nodes.find(n=>n.name==='Browser QA scheduled identity').parameters.jsCode;
const script=new vm.Script(`(()=>{${code}})()`);
function identity(id){return JSON.parse(JSON.stringify(script.runInNewContext({$execution:{id}},{timeout:100})))}

test('scheduled QA stays read-only with a stable UUID separated from inventory',()=>{
  const result=identity('845321');
  assert.deepEqual(result,[{json:{body:{key:'00000000-0000-4000-9000-000000845321',suite:'read_only'}}}]);
  assert.deepEqual(identity('845321'),result);
  assert.notDeepEqual(identity('845322'),result);
});
test('overflow, malformed and untrusted execution identifiers fail closed',()=>{
  for(const id of ['0','-1','1234567890123','1;fetch("https://example.invalid")',null])assert.throws(()=>identity(id));
});
