// A GIDP peer driven over standard input and output, one JSON object per line.
// The harness in interop/ (repository root) carries every wire object from
// one peer process to the other; this file adapts the TypeScript Agent to
// that line protocol. See interop/README.md for the commands.
import {createInterface} from 'node:readline';
import {mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {BudgetStore,ConfigurationError} from '../src/budget.ts';
import {Agent,Refusal} from '../src/agent.ts';
import {makeInterest,clone} from '../src/types.ts';
import type {Connection} from '../src/agent.ts';
import type {Level,Profile,Wire} from '../src/types.ts';

class LineConnection implements Connection {
 outbox:Wire[]=[];notes:unknown[]=[];retainsValues=true;offset=0;
 send(_from:string,_to:string,message:Wire){this.outbox.push(clone(message));}
 note(agent:string,event:string,detail:unknown){this.notes.push({agent,event,detail});}
 now(){return Date.now()+this.offset;}
 drain(){const out=this.outbox;this.outbox=[];return out;}
}

const link=new LineConnection();
let agent:Agent|undefined,role='A',peer='B',session:string|undefined;
const emitted:Wire[]=[];

function need():Agent{if(!agent)throw Error('init first');return agent;}
function sid():string{
 if(session)return session;
 const ids=[...need().sessions.keys()];if(ids.length!==1)throw Error('no session');return session=ids[0];
}

function handle(cmd:any):unknown{
 switch(cmd.op){
  case 'init':{
   role=cmd.role;peer=role==='A'?'B':'A';
   const profile:Profile|undefined=cmd.profile&&cmd.profile.profile?.id!=='core'?cmd.profile:undefined;
   // A profile's budget needs a public, finite hypothesis model (D07): the
   // harness derives it from the manifest (E-18), and each peer keeps its
   // own ledger.
   const budget=cmd.hypothesis_model?{budget:new BudgetStore(join(mkdtempSync(join(tmpdir(),'gidp-peer-')),'ledger.json')),budgetDomains:cmd.hypothesis_model}:{};
   // profiles/FORMAT.md: `conditionally_compatible` never satisfies a joint
   // predicate, and a responder that wants it to hold answers truthfully.
   // This engine predates that rule and coarsens every evaluation_only answer
   // by default (D06), so under a profile with joint predicates the peer is
   // deployed with coarsening off, as the co-investment demo is.
   const truthful=profile?.qualification.joint_predicates?.length?{coarsenEvaluationOnly:false}:{};
   // E-20: the side this agent takes under the profile, from the harness.
   const side=cmd.profile_role?{profileRole:cmd.profile_role}:{};
   agent=new Agent(role,makeInterest(`si:${role}`,cmd.setup??{},false),link,profile?{profile,...budget,...truthful,...side}:{});
   return {};
  }
  case 'open':session=need().open(peer,{purpose:cmd.purpose,max_depth:cmd.max_depth,profile:cmd.profile_id??'core',...(cmd.features?{features:cmd.features}:{})});return {};
  case 'ask':return {request_id:need().ask(sid(),cmd.claims).request_id};
  case 'request_disclosure':return {request_id:need().requestDisclosure(sid(),cmd.attribute,cmd.purpose).request_id};
  case 'request_consent':return {request_id:need().requestConsent(sid(),cmd.action,cmd.scope??[]).request_id};
  case 'receive':
   need().receive(peer,cmd.message,{hold:!!cmd.hold});
   if(!session&&cmd.message?.type==='SessionOpen')session=cmd.message.session_id;
   return {};
  case 'held':{
   const rec=need().sessions.get(sid())?.incoming.get(cmd.request_id);
   return {held:!!(rec&&rec.hold&&!rec.terminal)};
  }
  case 'approve':need().principalAnswers(sid(),cmd.granted,cmd.request_id);return {};
  case 'principal_answers':need().principalAnswers(sid(),cmd.granted);return {};
  case 'release':need().releaseDisclosure(sid(),cmd.request_id);return {};
  case 'expire':{
   // Advance this peer's clock past the request's deadline.
   const rec=need().sessions.get(sid())?.outgoing.get(cmd.request_id);
   if(rec)link.offset+=Math.max(0,Date.parse(rec.message.expires_at)-link.now()+1);
   need().tick();return {};
  }
  case 'expire_received':{
   // The held request's deadline has passed for the responder too. The
   // peer's clock is not moved: the other implementation runs on the wall
   // clock, and a skew would expire its next request here. The record is
   // discharged as tick() discharges an expired held question (§16.3).
   const rec=need().sessions.get(sid())?.incoming.get(cmd.request_id);
   if(rec&&rec.hold&&!rec.terminal){rec.terminal=true;rec.hold=false;}
   return {};
  }
  case 'set_authority':need().interest.authority[cmd.level as Level]=cmd.value;return {};
  case 'qualify':need().qualify(sid());return {qualified:need().observe(sid()).qualified_locally};
  case 'observe':{
   const a=need();
   if(!session&&a.sessions.size===0)return {state:'NO_SESSION'};
   const v=a.observe(sid());
   return {state:v.state,status:v.session_status,qualified:v.qualified_locally,opportunities_emitted:emitted.filter(m=>m.type==='Opportunity').length};
  }
  case 'opportunity':return {opportunity:need().opportunity(sid())};
  case 'handoff':need().handoff(sid(),cmd.target);return {};
  default:throw Error(`unknown op ${cmd.op}`);
 }
}

const rl=createInterface({input:process.stdin});
rl.on('line',line=>{
 if(!line.trim())return;
 let reply:any;
 try{reply={ok:true,...(handle(JSON.parse(line)) as object)};}
 catch(e){reply=e instanceof Refusal?{ok:false,refused:e.message,rule:e.rule}:e instanceof ConfigurationError?{ok:false,configuration_error:e.message}:{ok:false,error:e instanceof Error?e.message:String(e)};}
 const out=link.drain();emitted.push(...out);
 reply.out=out;reply.notes=link.notes.splice(0);
 process.stdout.write(JSON.stringify(reply)+'\n');
});

