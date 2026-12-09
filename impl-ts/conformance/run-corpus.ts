// Interpreter for the conformance corpus (conformance/README.md), with its
// expectations. Written after the clean-room evaluation, from the corpus
// README alone; it does not read the reference implementation's runner.
//
// Usage: node --experimental-strip-types conformance/run-corpus.ts [SCENARIOS_DIR] [--json]
import {readFileSync,readdirSync} from 'node:fs';
import {join,basename} from 'node:path';
import {fileURLToPath} from 'node:url';
import {MemoryLink} from '../src/memory.ts';
import {Agent,Refusal} from '../src/agent.ts';
import {validateWire} from '../src/schema.ts';
import {CORE} from '../src/types.ts';
import type {Level,Profile,Wire} from '../src/types.ts';

const root=fileURLToPath(new URL('..',import.meta.url));
export interface Check {step:number;what:string;ok:boolean;expected?:unknown;observed?:unknown}
export interface ScenarioResult {scenario:string;file:string;checks:Check[];schema_errors:string[];error?:string}

const roles=['A','B'] as const;
const other=(r:string)=>r==='A'?'B':'A';
const asList=(x:unknown)=>Array.isArray(x)?x:[x];

export function runScenario(path:string,profiles:Record<string,Profile>={}):ScenarioResult{
 const scenario=JSON.parse(readFileSync(path,'utf8'));
 const result:ScenarioResult={scenario:scenario.scenario,file:basename(path),checks:[],schema_errors:[]};
 const bus=new MemoryLink();
 const profileId=scenario.profile??'core';
 const profile=profileId==='core'?CORE:profiles[profileId];
 if(!profile){result.error=`unknown profile ${profileId}`;return result;}
 const options=profileId==='core'?{}:{profile};
 // Corpus convention: unset authority levels are false (laboratory=false).
 const agents:Record<string,Agent>={};
 for(const r of roles)agents[r]=bus.add(r,scenario.setup?.[r]??{},options,false);
 let id:string|undefined;
 let lastAsk:{expires_at:string}|undefined;
 let lastDisclosure:{from:string;request_id:string;undelivered:boolean}|undefined;
 const check=(step:number,what:string,expected:unknown,observed:unknown,ok?:boolean)=>{
  result.checks.push({step,what,ok:ok??JSON.stringify(observed)===JSON.stringify(expected),expected,observed});
 };
 const wireSince=(start:number)=>bus.events.slice(start).filter(e=>e.kind==='wire').map(e=>e.message as Wire);
 const responseTo=(start:number,requestId:string)=>wireSince(start).find(m=>'request_ref'in m&&m.request_ref===requestId) as any;
 // The corpus marks a question held for a PROBE approval with `hold`; a
 // request without it is read as approved by the receiver's Principal at once.
 // This implementation holds every request under approval_required (D18), so
 // the interpreter supplies that approval.
 const approveIfHeld=(receiver:Agent,requestId:string)=>{
  const rec=receiver.sessions.get(id!)?.incoming.get(requestId);
  if(rec&&rec.hold&&!rec.terminal){receiver.principalAnswers(id!,true,requestId);bus.flush();}
 };
 const forbid=(n:number,step:any,messages:unknown[])=>{
  for(const s of step.forbid_substrings??[]){
   const text=JSON.stringify(messages);
   check(n,`no trace of ${JSON.stringify(s)}`,false,text.includes(s));
  }
 };
 try{
  for(const [index,step] of (scenario.steps??[]).entries()){
   const n=index+1;
   const action=Object.keys(step).find(k=>!k.startsWith('expect')&&!k.startsWith('forbid')&&!k.startsWith('_'));
   if(!action)continue;
   const v=step[action]??{};
   const expectError=step.expect_error??v.expect_error;
   const start=bus.events.length;
   const role=v.role??v.from??'A';
   const agent=agents[role];
   let refused:unknown;
   const attempt=(fn:()=>void)=>{try{fn();}catch(e){if(e instanceof Refusal)refused=e.message;else throw e;}};
   if(action==='open'){
    attempt(()=>{id=agents.A.open('B',{purpose:v.purpose,max_depth:v.max_depth,profile:profileId});});
    bus.flush();
    const open=wireSince(start).find(m=>m.type==='SessionOpen') as any;
    if(open)approveIfHeld(agents.B,open.request_id);
    if(refused!==undefined)check(n,'open',undefined,refused,false);
    continue;
   }
   if(!id)throw Error('step before open');
   if(action==='ask'){
    if(v.hold)bus.configureNext(role,'CompatibilityRequest',{hold:true});
    let requestId:string|undefined;
    attempt(()=>{const r=agent.ask(id!,v.claims);requestId=r.request_id;if(v.hold)lastAsk={expires_at:r.expires_at};});
    bus.flush();
    if(expectError){check(n,'sender refuses to emit',true,refused!==undefined);continue;}
    if(refused!==undefined){check(n,'ask emitted',true,refused,false);continue;}
    if(!v.hold)approveIfHeld(agents[other(role)],requestId!);
    const response=requestId?responseTo(start,requestId):undefined;
    if(v.hold)check(n,'held: no response',undefined,response?.type);
    for(const e of step.expect_results??[]){
     const got=response?.results?.find((x:any)=>x.claim_id===e.claim_id);
     check(n,`result of ${e.claim_id}`,e.result,got?.result);
    }
    if(step.expect_status!==undefined)check(n,'session_status',step.expect_status,response?.session_status);
    forbid(n,step,[response]);
   }else if(action==='expire_ask'){
    if(!lastAsk)throw Error('no held ask');
    bus.advance(Math.max(0,Date.parse(lastAsk.expires_at)-bus.now()+1));
   }else if(action==='request_disclosure'){
    bus.configureNext(role,'DisclosureRequest',{hold:!!v.hold,blocked:!!v.undelivered});
    let requestId:string|undefined;
    attempt(()=>{requestId=agent.requestDisclosure(id!,v.attribute,v.purpose).request_id;});
    bus.flush();
    if(refused!==undefined){check(n,'disclosure request emitted',true,refused,false);continue;}
    if(v.hold||v.undelivered)lastDisclosure={from:role,request_id:requestId!,undelivered:!!v.undelivered};
    if(step.expect_disclosure!==undefined)check(n,'disclosure status',step.expect_disclosure,responseTo(start,requestId!)?.status);
    forbid(n,step,[responseTo(start,requestId!)]);
   }else if(action==='release_disclosure'){
    if(!lastDisclosure)throw Error('no held disclosure');
    if(lastDisclosure.undelivered)bus.deliver(lastDisclosure.request_id);
    else agents[other(lastDisclosure.from)].releaseDisclosure(id,lastDisclosure.request_id);
    bus.flush();
    if(step.expect_disclosure!==undefined)check(n,'disclosure status',step.expect_disclosure,responseTo(start,lastDisclosure.request_id)?.status);
   }else if(action==='request_consent'){
    let requestId:string|undefined;
    attempt(()=>{requestId=agent.requestConsent(id!,v.action,v.scope??[]).request_id;});
    bus.flush();
    if(expectError){check(n,'sender refuses to emit',true,refused!==undefined);continue;}
    if(refused!==undefined){check(n,'consent request emitted',true,refused,false);continue;}
    if(step.expect_consent!==undefined)check(n,'consent status',step.expect_consent,responseTo(start,requestId!)?.status);
   }else if(action==='principal_answers'){
    agent.principalAnswers(id,v.granted);bus.flush();
   }else if(action==='set_authority'){
    agent.interest.authority[v.level as Level]=v.value;
   }else if(action==='qualify'){
    agent.qualify(id);bus.flush();
    check(n,`${role} QUALIFIED`,v.expect,agent.observe(id).qualified_locally);
   }else if(action==='opportunities'){
    const emitted=bus.events.filter(e=>e.kind==='wire'&&e.from===role&&e.message?.type==='Opportunity'&&e.message.session_id===id).length;
    check(n,`${role} Opportunities emitted`,v.expect,emitted);
   }else if(action==='state'||action==='status'){
    const view=agent.observe(id);
    const observed=action==='state'?view.state:view.session_status;
    check(n,`${role} ${action}`,v.expect,observed,asList(v.expect).includes(observed));
   }else if(action==='opportunity'){
    let o:any;attempt(()=>{o=agent.opportunity(id!);});
    if(refused!==undefined){check(n,'opportunity built',true,refused,false);continue;}
    if(v.expect_contingent_on!==undefined)check(n,'contingent_on',[...v.expect_contingent_on].sort(),[...(o.contingent_on??[])].sort());
    forbid(n,v,[o]);
   }else if(action==='handoff'){
    attempt(()=>{agent.handoff(id!,v.target);});
    bus.flush();
    if(expectError){check(n,'sender refuses to emit',true,refused!==undefined);continue;}
    if(refused!==undefined){check(n,'handoff emitted',true,refused,false);continue;}
    if(v.expect_recipient_error){
     const close=wireSince(start).find(m=>m.type==='SessionClose'&&bus.events.find(e=>e.message===m)?.from===other(role)) as any;
     check(n,'recipient refuses the Handoff',true,!!close,!!close);
    }
   }else throw Error(`unsupported step ${action}`);
  }
 }catch(e){result.error=e instanceof Error?e.message:String(e);}
 for(const e of bus.events)if(e.message)for(const err of validateWire(e.message,profile))result.schema_errors.push(`${e.message.type}: ${err}`);
 return result;
}

export function loadProfiles():Record<string,Profile>{
 const dir=join(root,'../profiles');const out:Record<string,Profile>={};
 for(const f of readdirSync(dir))if(f.endsWith('.profile.json')){const p=JSON.parse(readFileSync(join(dir,f),'utf8'));out[p.profile.id]=p;}
 return out;
}

if(import.meta.url===`file://${process.argv[1]}`){
 const dir=process.argv.slice(2).find(a=>!a.startsWith('--'))??join(root,'../conformance/scenarios');
 const profiles=loadProfiles();
 const results=readdirSync(dir).filter(f=>f.endsWith('.json')).sort().map(f=>runScenario(join(dir,f),profiles));
 let checks=0,failed=0;
 for(const r of results){
  const bad=r.checks.filter(c=>!c.ok);checks+=r.checks.length;failed+=bad.length;
  const ok=!bad.length&&!r.error&&!r.schema_errors.length;
  console.log(`${ok?'PASS':'FAIL'} ${r.file} (${r.checks.length-bad.length}/${r.checks.length})`);
  for(const c of bad)console.log(`     step ${c.step} ${c.what}: expected ${JSON.stringify(c.expected)}, observed ${JSON.stringify(c.observed)}`);
  if(r.error)console.log(`     error: ${r.error}`);
  for(const s of r.schema_errors)console.log(`     schema: ${s}`);
 }
 const summary={scenarios:results.length,passed:results.filter(r=>!r.error&&!r.schema_errors.length&&r.checks.every(c=>c.ok)).length,checks,failed_checks:failed};
 console.log(JSON.stringify(summary));
 if(process.argv.includes('--json'))console.log(JSON.stringify(results,null,1));
 process.exitCode=summary.passed===summary.scenarios?0:1;
}
