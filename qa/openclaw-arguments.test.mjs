import test from 'node:test';
import assert from 'node:assert/strict';
import {validateFixedArguments} from '../openclaw/retailops/arguments.js';

const empty={type:'object',properties:{},additionalProperties:false};
const uuid={type:'string',pattern:'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$'};
const incident={type:'object',properties:{run_id:uuid},required:['run_id'],additionalProperties:false};
const qa={type:'object',properties:{key:uuid},required:['key'],additionalProperties:false};
class InputError extends Error {}

test('read tools accept only the empty argument object',()=>{
  assert.deepEqual(validateFixedArguments(empty,{}),{});
  for(const input of [null,undefined,[],'select * from secrets']){
    assert.throws(()=>validateFixedArguments(empty,input,InputError),InputError);
  }
  assert.throws(()=>validateFixedArguments(empty,{sql:'select * from secrets'},InputError),InputError);
});
test('write tools require the correct UUID field and forbid hidden actions',()=>{
  const id='00000000-0000-0000-0000-000000000001';
  assert.deepEqual(validateFixedArguments(incident,{run_id:id}),{run_id:id});
  assert.deepEqual(validateFixedArguments(qa,{key:id}),{key:id});
  for(const [schema,input] of [[incident,{}],[incident,{key:id}],[qa,{run_id:id}],
    [incident,{run_id:'invalid'}],[qa,{key:123}],[qa,{key:id,shell:'whoami'}]]){
    assert.throws(()=>validateFixedArguments(schema,input,InputError),InputError);
  }
});
test('validation errors never echo malicious argument content',()=>{
  assert.throws(()=>validateFixedArguments(incident,{run_id:'SECRET-DO-NOT-ECHO'},InputError),e=>e instanceof InputError&&!e.message.includes('SECRET'));
});
