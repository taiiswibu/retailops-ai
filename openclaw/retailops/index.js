import { definePluginEntry } from 'openclaw/plugin-sdk/plugin-entry';
import { ToolArgumentValidationError } from 'openclaw/plugin-sdk/tool-plugin';
import { validateFixedArguments } from './arguments.js';

const root = 'http://127.0.0.1:8000/api/v1/store/service/operations/';
const empty = {type:'object',properties:{},additionalProperties:false};
const uuid = {type:'string',pattern:'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$'};
const definitions = [
  ['retailops_health','Read LIVE frontend/API/database health and revision.','health','GET',empty],
  ['retailops_n8n','Read n8n readiness. Does not prove owner login or schedule state.','n8n','GET',empty],
  ['retailops_reports','Read recent agent metadata; excludes customer records and report content.','reports','GET',empty],
  ['retailops_request_qa','Ask n8n Master to run fixed read-only Playwright QA. Reuse key for replay.','request-qa','POST',
    {type:'object',properties:{key:uuid},required:['key'],additionalProperties:false}],
  ['retailops_results','Read bounded QA/incident evidence and filtered browser logs.','results','GET',empty],
  ['retailops_copilot_reporting','Create three draft reports through n8n for a claimed Admin Copilot job key. No delivery.','copilot-reporting','POST',
    {type:'object',properties:{key:uuid},required:['key'],additionalProperties:false}],
  ['retailops_propose_incident','Create an idempotent incident proposal from a completed QA run. Manager approval required before repair.','incidents','POST',
    {type:'object',properties:{run_id:uuid},required:['run_id'],additionalProperties:false}],
];

export default definePluginEntry({
  id:'retailops-operations',name:'RetailOps Operations',
  description:'Fixed LIVE tools without shell, SQL, secrets, notifications or deploy.',
  register(api) {
    for(const [name,description,endpoint,method,parameters] of definitions) api.registerTool({
      name,description,parameters,
      prepareArguments(args) {
        return validateFixedArguments(parameters, args, ToolArgumentValidationError);
      },
      async execute(_id, args) {
        // The pinned HTTP tools bridge can call execute without native preparation.
        // Reject locally as structured data, before auth lookup or downstream fetch.
        try { validateFixedArguments(parameters, args); }
        catch {
          const details = {status:'rejected',code:'invalid_arguments',message:'Use only the declared fields and valid UUIDs.'};
          return {content:[{type:'text',text:JSON.stringify(details)}],details};
        }
        const token = process.env.RETAILOPS_OPERATIONS_TOKEN;
        if(!token) throw new Error('Operations token not configured');
        const response = await fetch(root + endpoint, {method,redirect:'error',
          signal:AbortSignal.timeout(method === 'POST' && endpoint === 'request-qa' ? 220000 : endpoint === 'copilot-reporting' ? 120000 : 10000),
          headers:{'Content-Type':'application/json','X-RetailOps-Operations':token},
          ...(method==='POST' ? {body:JSON.stringify(args)} : {})});
        if(!response.ok) throw new Error(`RetailOps ${endpoint}: HTTP ${response.status}`);
        const details = await response.json();
        return {content:[{type:'text',text:JSON.stringify(details)}],details};
      },
    });
  },
});
