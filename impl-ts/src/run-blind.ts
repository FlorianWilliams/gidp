import {readFileSync,writeFileSync,mkdirSync,readdirSync} from 'node:fs';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {MemoryLink} from './memory.ts';
import {Agent,Refusal} from './agent.ts';
import type {Event} from './memory.ts';
import type {Profile,Role,Wire} from './types.ts';
import {validateWire} from './schema.ts';
const root=fileURLToPath(new URL('..',import.meta.url));
export function sourceDigest(){
 const files:string[]=[];for(const directory of ['src','tests','../impl/schema','../profiles'])for(const f of readdirSync(join(root,directory)).sort())if(/\.(ts|json)$/.test(f))files.push(`${directory}/${f}`);
 files.push('package.json','tsconfig.json');files.sort();
 const h=createHash('sha256');for(const f of files)h.update(f+'\0').update(readFileSync(join(root,f))).update('\0');return h.digest('hex');
}
function runScenario(scenario:any){
 const bus=new MemoryLink(),profile=JSON.parse(readFileSync(join(root,'../profiles/co-investment-0.1.profile.json'),'utf8')) as Profile;
 const setup=scenario.setup??{};
 const normalize=(fixture:any)=>({...fixture,authority:Object.fromEntries(Object.entries(fixture.authority??{}).map(([k,v])=>[k,v==='true'?true:v==='false'?false:v]))});
 const A=bus.add('A',normalize(setup.A??{}), {profile},true),B=bus.add('B',normalize(setup.B??{}), {profile},true);
 const agents:Record<string,Agent>={A,B};let id:string|undefined;
 let lastAsk:{from:string;request_id:string;expires_at:string}|undefined,lastDisclosure:{from:string;request_id:string;undelivered:boolean}|undefined;
 const steps:any[]=[];
 const observe=()=>Object.fromEntries(Object.entries(agents).map(([r,a])=>[r,id&&a.sessions.has(id)?a.observe(id):{state:'NO_SESSION'}]));
 for(const [index,step]of (scenario.steps??[]).entries()){
  const start=bus.events.length;const action=Object.keys(step).find(k=>!['hold','undelivered','note'].includes(k))!;
  const v=step[action]??{};let result:unknown;
  try{
   const role=v.role??v.from??'A',agent=agents[role];if(!agent)throw Error('Unknown role '+role);
   const hold=v.hold??step.hold,undelivered=v.undelivered??step.undelivered;
   if(action==='open'){id=A.open('B',{purpose:v.purpose,max_depth:v.max_depth,profile:v.profile??scenario.profile??setup.profile??'core',features:v.features});result={session_id:id};}
   else if(!id)throw new Refusal('§13','No session opened');
   else if(action==='ask'){
    if(hold)bus.configureNext(role,'CompatibilityRequest',{hold:true});const r=agent.ask(id,v.claims,{allowed_results:v.allowed_results});if(hold)lastAsk={from:role,request_id:r.request_id,expires_at:r.expires_at};result={request_id:r.request_id};
   }else if(action==='expire_ask'){
    if(!lastAsk)throw new Refusal('scenario README','No held ask');bus.advance(Math.max(0,Date.parse(lastAsk.expires_at)-bus.now()+1));result={expired_request:lastAsk.request_id};
   }else if(action==='request_disclosure'){
    bus.configureNext(role,'DisclosureRequest',{hold:!!hold,blocked:!!undelivered});
    const r=agent.requestDisclosure(id,v.attribute,v.purpose,{...(v.requested_surface?{requested_surface:v.requested_surface}:{}),...(v.retention?{retention:v.retention}:{}),...(v.reciprocal!==undefined?{reciprocal:v.reciprocal}:{})});
    if(hold||undelivered)lastDisclosure={from:role,request_id:r.request_id,undelivered:!!undelivered};result={request_id:r.request_id};
   }else if(action==='release_disclosure'){
    if(!lastDisclosure)throw new Refusal('scenario README','No held disclosure');const receiver=agents[lastDisclosure.from==='A'?'B':'A'];
    if(lastDisclosure.undelivered)bus.deliver(lastDisclosure.request_id);else receiver.releaseDisclosure(id,lastDisclosure.request_id);result={released_request:lastDisclosure.request_id};
   }else if(action==='request_consent'){result=agent.requestConsent(id,v.action,v.scope??[],v.reciprocal??false);}
   else if(action==='principal_answers'){agent.principalAnswers(id,v.granted,v.request_id);result={principal:role,granted:v.granted};}
   else if(action==='qualify'){result={transition_fired:agent.qualify(id)};}
   else if(action==='state'||action==='status'){result=agent.observe(id);}
   else if(action==='opportunity'){result=agent.opportunity(id);}
   else if(action==='handoff'){const target=typeof v.target==='string'?{kind:'protocol' as const,protocol_ref:v.target}:v.target;result=agent.handoff(id,target,{...(v.authorized_scope?{authorized_scope:v.authorized_scope}:{}),...(v.approved!==undefined?{approved:v.approved}:{})});}
   else throw Error('Unsupported scenario step '+action);
   bus.flush();
  }catch(e){result={refused:true,rule:e instanceof Refusal?e.rule:'adapter error',reason:e instanceof Error?e.message:String(e)};bus.flush();}
  steps.push({step:index+1,command:step,result,events:bus.events.slice(start),views:observe()});
 }
 const schemaErrors=bus.events.filter(e=>e.message).flatMap(e=>validateWire(e.message,profile).map(error=>({event:e.index,error})));
 return{id:scenario.id??scenario.scenario??'',report:scenario.report??null,steps,final_views:observe(),schema_errors:schemaErrors,wire_count:bus.events.filter(e=>e.kind==='wire').length,opportunities:bus.events.filter(e=>e.message?.type==='Opportunity').map(e=>e.message),handoffs:bus.events.filter(e=>e.message?.type==='Handoff').map(e=>e.message)};
}
const json=(x:unknown)=>'```json\n'+JSON.stringify(x,null,2)+'\n```';
function markdown(name:string,scenario:any,result:ReturnType<typeof runScenario>,digest:string){
 const lines=[`# ${name}: blind run report`, '',`Frozen code digest: \`${digest}\`. No comparison with an expected outcome is made.`,
 '', '## Conventions declared before reading', '',
 'D02: omitted authority levels filled by the explicit laboratory preset (PROBE/DISCLOSE true, INTRODUCE approval_required; COMMIT false). D03: core when the scenario names no profile, local requirements added. D06: a private compatible is coarsened by default. D09/D21: simulated clock, automatic transitions and separate views. These conventions are not attributed to the specification.',
 '', '## The scenario\'s report field', '',json(scenario.report??null),'','## Observable summary','',json({wire_count:result.wire_count,opportunities:result.opportunities.length,handoffs:result.handoffs.length,schema_errors:result.schema_errors,final_views:result.final_views}), '', '## Trace by step'];
 for(const step of result.steps){lines.push('',`### Step ${step.step}`,'',json(step.command),'','Local result:','',json(step.result),'','Emissions and local events (local means not transmitted):','',step.events.length?json(step.events):'No further message or event.','','Views after delivery of the available messages:','',json(step.views));}
 return lines.join('\n')+'\n';
}
const scenarioDirectory=process.argv[2];if(!scenarioDirectory)throw Error('Usage: node --experimental-strip-types src/run-blind.ts SCENARIOS_DIR [RUN_OUTPUT_DIR]');
const output=resolve(process.argv[3]??join(root,'REPORTS'));mkdirSync(output,{recursive:true});
const before=sourceDigest();const index:any[]=[];const started=new Date().toISOString();
// One process, one pass, immutable implementation: every blind scenario is run here.
for(const file of readdirSync(scenarioDirectory).filter(f=>/^t\d+\.json$/.test(f)).sort()){
 const name=file.slice(0,-5),bytes=readFileSync(join(scenarioDirectory,name+'.json')),scenario=JSON.parse(bytes.toString());
 let result:ReturnType<typeof runScenario>;
 try{result=runScenario(scenario);}catch(error){result={id:scenario.scenario??name,report:scenario.report??null,steps:[{step:0,command:'setup',result:{refused:true,rule:'adapter error',reason:error instanceof Error?error.message:String(error)},events:[],views:{}}],final_views:{},schema_errors:[],wire_count:0,opportunities:[],handoffs:[]};}
 const input_sha256=createHash('sha256').update(bytes).digest('hex');
 writeFileSync(join(output,name+'.json'),JSON.stringify({code_sha256:before,input_sha256,...result},null,2)+'\n');
 writeFileSync(join(output,name+'.md'),markdown(name,scenario,result,before));
 index.push({scenario:name,input_sha256,steps:result.steps.length,messages:result.wire_count,opportunities:result.opportunities.length,handoffs:result.handoffs.length,schema_errors:result.schema_errors.length,adapter_errors:result.steps.filter(x=>x.result?.rule==='adapter error').length,states:result.final_views,report:scenario.report});
}
const after=sourceDigest();if(before!==after)throw Error('Implementation changed during the batch');
writeFileSync(join(output,'RUN.json'),JSON.stringify({started,finished:new Date().toISOString(),code_sha256_before:before,code_sha256_after:after,unmodified:before===after,scenarios:index},null,2)+'\n');
console.log(JSON.stringify({started,finished:new Date().toISOString(),code_sha256:before,unmodified:before===after,scenarios:index},null,2));
