import {BudgetStore,ConfigurationError} from './budget.ts';
import {validateWire} from './schema.ts';
import {candidate,coarsen,exposure,granularity,held,hierarchy,identity,parseClass,policyOf,privateFragment,truthful,valueOf} from './evaluate.ts';
import {canonical,clone,CORE,LEVELS,RESULTS,unique} from './types.ts';
import type {Accept,Answer,Ask,Claim,CloseReason,Consent,ConsentAction,Decision,DesiredTally,Disclosure,Disclose,Fixture,Handoff,IdentityStatus,Interest,JSONValue,Level,Open,Opportunity,Profile,Request,Response,Result,Role,State,Status,Wire} from './types.ts';

export interface Connection {send(from:string,to:string,message:Wire):void; note(agent:string,event:string,detail:unknown):void; now():number; retainsValues:boolean;}
export interface Proposition {sender:string;claim:Claim;result?:Result;active:boolean;requires:string[]}
interface RequestRecord {message:Request;terminal:boolean;provisional:boolean;hold?:boolean;approval?:boolean;condition?:'reciprocal'|'verified'}
interface Pending {request_id:string;sender:string;type:'DisclosureRequest'|'ConsentRequest';base:State}
interface Grant {issuer:string;action:ConsentAction;scope:string[];expires:number;principal:boolean}
interface CachedValue {value:JSONValue;retention?:string}
export interface Session {
 id:string;peer:string;initiator:string;purpose:string;profile:Profile;depth:'network'|'session';features:string[];expires:number;
 phase:State;qualified:boolean;closeReason?:CloseReason;pending:Map<string,Pending>;propositions:Map<string,Proposition>;
 outgoing:Map<string,RequestRecord>;incoming:Map<string,RequestRecord>;lastResponderStatus?:Status;
 grants:Grant[];identity:Record<string,IdentityStatus>;received:Map<string,CachedValue>;released:Set<string>;
 peerContingencies:Set<string>;learnedDependencies:Set<string>;opportunity?:Opportunity;snapshot?:Opportunity;
 approvals:Set<string>;handedValues?:Record<string,JSONValue>;handoffScope?:Level[];trust:string[];
}
export interface AgentOptions {
 profile?:Profile;maxDepth?:'network'|'session';features?:string[];trustProperties?:string[];
 budget?:BudgetStore;budgetDomains?:Record<string,JSONValue[]>;
 profileRole?:string;
 evaluate?:(claim:Claim,interest:Interest,received:ReadonlyMap<string,CachedValue>)=>{result:Result;requires?:string[]}|undefined;
 disclosureConditions?:Record<string,{reciprocal?:boolean;verification_required?:string[];allowFirst?:boolean}>;
 verifyCredential?:(reference:string,credential:unknown)=>boolean;
 evidence?:(level:Level)=>{ref:string;verify:()=>boolean}|undefined;
 verifyEvidence?:(level:Level,ref:string)=>boolean;
 coarsenEvaluationOnly?:boolean;
}
export class Refusal extends Error {rule:string;constructor(rule:string,message:string){super(message);this.rule=rule;}}
const allowedProbe=new Set<State>(['PROBING','DISCLOSURE_PENDING','CONSENT_PENDING','QUALIFIED','CONSENTED']);
const allowedRequest=new Set<State>(['PROBING','QUALIFIED','CONSENTED']);
const propositionKey=(sender:string,id:string)=>canonical([sender,id]);
const SUPPORTED_FEATURES=['dependency_primitives','desired_claims'];
const terminal=(m:Response)=>m.type==='DisclosureResponse'?['granted','declined'].includes(m.status):m.type==='ConsentResponse'?m.status!=='pending_principal_approval':true;

export class Agent {
 readonly id:string;interest:Interest;readonly options:AgentOptions;readonly sessions=new Map<string,Session>();
 readonly profiles=new Map<string,Profile>();readonly projections=new Map<string,{active:boolean;expires:number}>();
 readonly withdrawers=new Set<()=>void>();
 private counter=0;private verified=new Set<string>();private bus:Connection;
 constructor(id:string,interest:Interest,bus:Connection,options:AgentOptions={}){
  this.id=id;this.interest=interest;this.bus=bus;this.options=options;this.profiles.set('core',CORE);
  if(options.profile)this.profiles.set(options.profile.profile.id,options.profile);
  if(options.features?.some(f=>!SUPPORTED_FEATURES.includes(f)))throw new Refusal('§19.2','This implementation supports only the bilateral dependency_primitives feature and the 0.2 desired_claims feature');
  if(!Object.hasOwn(interest.policy,'principal_identity'))throw new Refusal('§10.6','principal_identity requires its own policy');
  for(const [k,v] of Object.entries(interest.policy))for(const c of typeof v==='string'?[v]:Object.values(v)){
   const pc=parseClass(c);if((k==='principal_identity'||options.profile?.attributes[k]?.identifying)&&exposure[pc.surface]<3)throw new Refusal('§10.6','identity surface is too exposed');
  }
  if(interest.authority.COMMIT!==false)throw new Refusal('§16.1','COMMIT must be false');
 }
 private note(event:string,detail:unknown){this.bus.note(this.id,event,detail);}
 private refuse(rule:string,message:string):never {this.note('refusal',{rule,message});throw new Refusal(rule,message);}
 private active(){if(this.interest.state!=='ACTIVE'||!this.interest.confirmed||this.bus.now()<Date.parse(this.interest.validity.not_before)||this.bus.now()>=Date.parse(this.interest.validity.expires_at))this.refuse('§§9.2,9.4,17.1','Standing Interest unavailable');}
 private idFor(kind:string){return`${this.id}-${kind}-${++this.counter}`;}
 private envelope(type:string,s:Session,request=false):any{return{type,version:'gidp/0.2',session_id:s.id,expires_at:new Date(Math.min(s.expires,this.bus.now()+(request?300000:3600000))).toISOString()};}
 private baseSession(id:string,peer:string,initiator:string,purpose:string,profile:Profile,expires:number,depth:'network'|'session'):Session {
  return{id,peer,initiator,purpose,profile,depth,features:[],expires,phase:'REQUESTED',qualified:false,pending:new Map(),propositions:new Map(),outgoing:new Map(),incoming:new Map(),grants:[],identity:{[this.id]:'not_requested',[peer]:'not_requested'},received:new Map(),released:new Set(),peerContingencies:new Set(),learnedDependencies:new Set(),approvals:new Set(this.interest.pre_approved),trust:[...this.options.trustProperties??[]]};
 }
 session(id:string):Session {const s=this.sessions.get(id);if(!s)this.refuse('§16.3','Unknown session');return s;}
 state(s:Session):State {
  if(['REQUESTED','CLOSED','HANDED_OFF'].includes(s.phase))return s.phase;
  if([...s.pending.values()].some(x=>x.type==='DisclosureRequest'))return'DISCLOSURE_PENDING';
  if(s.pending.size)return'CONSENT_PENDING';return s.phase;
 }
 private ensure(s:Session){this.active();if(s.phase==='CLOSED'||s.phase==='HANDED_OFF')this.refuse('§17.2','Terminal session');if(this.bus.now()>=s.expires){this.close(s,'expired');this.refuse('§17.2','Session expired');}}
 private validate(s:Session,m:Wire){const errors=validateWire(m,s.profile);if(errors.length)this.refuse('§14',errors.join('; '));}
 private send(s:Session,m:Wire){this.validate(s,m);this.bus.send(this.id,s.peer,clone(m));}
 private canAnswer(s:Session,r:Request):boolean {
  if(!s.incoming.has(r.request_id)||s.incoming.get(r.request_id)!.terminal||['CLOSED','HANDED_OFF'].includes(s.phase))return false;
  if(this.bus.now()>=s.expires||this.bus.now()>=Date.parse(r.expires_at)){this.close(s,'expired',r.request_id);return false;}
  return true;
 }
 private register(s:Session,r:Request,outgoing:boolean){
  if(s.incoming.has(r.request_id)||s.outgoing.has(r.request_id))this.refuse('§14','request_id not unique in session');
  (outgoing?s.outgoing:s.incoming).set(r.request_id,{message:clone(r),terminal:false,provisional:false});
 }
 private startPending(s:Session,r:Disclose|Consent,sender:string){
  if(s.pending.has(sender))this.refuse('§17.2 / D11','A disclosure or consent is already pending in this direction');
  if(!allowedRequest.has(s.phase))this.refuse('§17.2','This phase cannot open disclosure/consent');
  s.pending.set(sender,{request_id:r.request_id,sender,type:r.type,base:s.phase});
 }
 private finishPending(s:Session,r:Disclose|Consent,sender:string,granted:boolean){
  const pending=s.pending.get(sender);if(!pending||pending.request_id!==r.request_id)this.refuse('§14','Response does not match pending request');
  s.pending.delete(sender);
  if(r.type==='ConsentRequest'&&granted&&['QUALIFIED','CONSENTED'].includes(pending.base))s.phase='CONSENTED';
  // The phase never moves backwards when the opposite direction finishes later.
 }
 open(peer:string,opts:{purpose:string;max_depth?:'network'|'session';profile?:string;features?:string[];projection_ref?:string;trust_context?:Record<string,JSONValue>;approved?:boolean;session_id?:string}):string{
  this.active();if(this.interest.authority.PROBE===false)this.refuse('§16','PROBE denied');
  if(this.interest.authority.PROBE==='approval_required'&&!opts.approved)this.refuse('§16.1','Opening requires a local Principal decision');
  const profile=this.profiles.get(opts.profile??this.options.profile?.profile.id??'core');if(!profile)this.refuse('§21','Unknown profile');
  this.checkBudget(profile);
  const sid=opts.session_id??this.idFor('session');if(this.sessions.has(sid))this.refuse('§17.2','Session identifier already used');
  const s=this.baseSession(sid,peer,this.id,opts.purpose,profile,this.bus.now()+3600000,opts.max_depth??'session');
  const m:Open={...this.envelope('SessionOpen',s),request_id:this.idFor('request'),initiator:this.id,purpose:opts.purpose,max_depth:s.depth,profile:profile.profile.id,features:opts.features??this.options.features??['dependency_primitives'],...(opts.projection_ref?{projection_ref:opts.projection_ref}:{}),...(opts.trust_context?{trust_context:clone(opts.trust_context)}:{})};
  this.validate(s,m);this.sessions.set(sid,s);
  this.register(s,m,true);this.send(s,m);return sid;
 }
 ask(id:string,claims:(Omit<Claim,'claim_id'>&{claim_id?:string})[],opts:{allowed_results?:Result[];approved?:boolean}={}):Ask{
  const s=this.session(id);this.ensure(s);
  if(!allowedProbe.has(this.state(s)))this.refuse('§13','Claims require SessionAccept');
  if(this.interest.authority.PROBE===false||(this.interest.authority.PROBE==='approval_required'&&!opts.approved))this.refuse('§16','Local PROBE not authorized');
  for(const c of claims)if(privateFragment(this.interest,c.key,c.value,s.trust))this.refuse('§14.3 / D10','Candidate contains a local private value');
  const r:Ask={...this.envelope('CompatibilityRequest',s,true),request_id:this.idFor('request'),claims:claims.map(c=>({...c,claim_id:c.claim_id??this.idFor('claim')})),allowed_results:opts.allowed_results??[...RESULTS]};
  const errors=validateWire(r,s.profile);if(errors.length)this.refuse('§14.3',errors.join('; '));
  this.recordClaims(s,r,this.id);this.register(s,r,true);this.send(s,r);return r;
 }
 requestDisclosure(id:string,attribute:string,purpose:string,opts:Partial<Pick<Disclose,'requested_surface'|'intended_use'|'retention'|'reciprocal'>>={}):Disclose{
  const s=this.session(id);this.ensure(s);
  if(opts.retention&&opts.retention!=='unrestricted')this.refuse('§10.7','This binding cannot guarantee deletion of every copy and derivation');
  const r:Disclose={...this.envelope('DisclosureRequest',s,true),request_id:this.idFor('request'),attribute,purpose,requested_surface:'session',intended_use:'compatibility_evaluation',...opts};
  this.validate(s,r);
  this.startPending(s,r,this.id);this.register(s,r,true);this.send(s,r);return r;
 }
 requestConsent(id:string,action:ConsentAction,scope:string[],reciprocal=false):Consent{
  const s=this.session(id);this.ensure(s);
  if(action!=='disclose_attributes'&&!s.qualified)this.refuse('§14.5','Action requires qualification');
  const r:Consent={...this.envelope('ConsentRequest',s,true),request_id:this.idFor('request'),action,scope,reciprocal,binding_commitment:false};
  this.validate(s,r);
  this.startPending(s,r,this.id);this.register(s,r,true);this.send(s,r);return r;
 }
 private recordClaims(s:Session,r:Ask,sender:string){
  const ids=new Set<string>(),withdraw=new Set<string>();
  for(const c of r.claims){
   // 0.2 draft (E-25): a desired claim travels only where the feature is in force.
   if(c.desired&&!s.features.includes('desired_claims'))this.refuse('§14.1','desired claim without the desired_claims feature');
   const k=propositionKey(sender,c.claim_id);if(ids.has(k)||s.propositions.has(k))this.refuse('§14.2','claim_id already used by sender');ids.add(k);
   for(const old of c.supersedes??[]){const ok=propositionKey(sender,old),p=s.propositions.get(ok);if(!p||!p.active||(!p.result&&!this.expiredUnanswered(s,sender,old))||p.result==='incompatible'||withdraw.has(ok))this.refuse('§14.2','Invalid supersedes');withdraw.add(ok);}
  }
  for(const k of withdraw)s.propositions.get(k)!.active=false;
  for(const c of r.claims){s.propositions.set(propositionKey(sender,c.claim_id),{sender,claim:clone(c),active:true,requires:[]});
   if(sender!==this.id&&c.key==='conditional_on'){const v=Array.isArray(c.value)?c.value:[c.value];for(const x of v)if(typeof x==='string')s.learnedDependencies.add(x);}
  }
 }
 // 0.2 draft (session model, Unanswered propositions): the sender of a claim whose request expired without a terminal may supersede it.
 private expiredUnanswered(s:Session,sender:string,claimId:string):boolean{
  const records=sender===this.id?s.outgoing:s.incoming;
  for(const rec of records.values()){
   if(rec.message.type!=='CompatibilityRequest'||!rec.message.claims.some(c=>c.claim_id===claimId))continue;
   return rec.terminal||this.bus.now()>=Date.parse(rec.message.expires_at);
  }
  return false;
 }
 private standing(s:Session){return[...s.propositions.values()].filter(p=>p.active);}
 // 0.2 draft (E-25): a desired proposition is not an entry condition.
 private conditions(s:Session){return this.standing(s).filter(p=>!p.claim.desired);}
 private eligibility(s:Session):boolean{
  const props=this.conditions(s);if(!props.length||s.pending.size||!props.some(p=>p.result==='compatible')||props.some(p=>!['compatible','conditionally_compatible'].includes(p.result??'')||p.requires.some(k=>!s.received.has(k))))return false;
  const keys=new Set(props.map(p=>p.claim.key));
  if(unique([...s.profile.qualification.required_dimensions,...this.interest.required_dimensions]).some(k=>!keys.has(k)))return false;
  for(const joint of s.profile.qualification.joint_predicates??[]){
   // The predicate's wire form (profile format): compatible answers on its key and operator, in each direction on the same value, or in one.
   const w=joint.wire;if(!w)return false; // A predicate with no wire form cannot be assumed true.
   const candidates=props.filter(p=>p.claim.key===w.key&&p.claim.operator===w.operator&&p.result==='compatible');
   const holds=w.satisfied_when==='one_direction'?candidates.length>0:candidates.some(a=>candidates.some(b=>a.sender!==b.sender&&canonical(a.claim.value)===canonical(b.claim.value)));
   if(!holds)return false;
  }
  return true;
 }
 status(s:Session):Status{
  if(this.conditions(s).some(p=>p.result==='incompatible'))return'incompatible';
  if(s.phase==='CLOSED')return'closed';
  if(s.qualified)return'potentially_compatible';
  if(this.eligibility(s)&&(this.id!==s.initiator||s.lastResponderStatus==='potentially_compatible'))return'potentially_compatible';
  return'open';
 }
 private permitted(s:Session):string[]{
  if(this.status(s)==='incompatible'||s.phase==='CLOSED')return['close'];
  const p=['compatibility_request','close'];
  if(!s.pending.has(s.peer)&&allowedRequest.has(s.phase))p.push('disclosure_request','consent_request');
  if(s.qualified&&!s.pending.size)p.push('handoff');return p;
 }
 private hasGrant(s:Session,issuer:string,action:ConsentAction,key:string):boolean{return s.grants.some(g=>g.issuer===issuer&&g.action===action&&g.scope.includes(key)&&g.expires>this.bus.now());}
 private approved(s:Session,r:Request,key?:string){return s.incoming.get(r.request_id)?.approval===true||s.approvals.has(key??'');}
 private policyPermits(s:Session,key:string,surface:'network'|'session'='session',r?:Request):'yes'|'no'|'approval'|'consent'{
  const c=parseClass(policyOf(this.interest,key,s.trust));
  if(c.surface==='local')return'no';
  if(c.surface==='network'&&!s.trust.includes('trusted_network_member'))return'no';
  if(exposure[c.surface]>exposure[s.depth]||exposure[c.surface]>exposure[surface])return'no';
  if(c.gate==='principal_approval'&&!(r&&this.approved(s,r,key))&&!s.approvals.has(key)&&!s.grants.some(g=>g.issuer===this.id&&g.scope.includes(key)&&g.principal&&g.expires>this.bus.now()))return'approval';
  const action=identity(s.profile,key)?'reveal_identity':'disclose_attributes';
  if(c.gate==='consent'&&!this.hasGrant(s,this.id,action,key))return'consent';return'yes';
 }
 private ownContingencies(s:Session):string[]{
  if(!this.interest.conditional_on.length)return[];
  const c=policyOf(this.interest,'conditional_on',s.trust);if(c==='never')return[];
  return this.policyPermits(s,'conditional_on')==='yes'?clone(this.interest.conditional_on):['undisclosed'];
 }
 private contingencies(s:Session):string[]{return unique([...this.ownContingencies(s),...s.peerContingencies,...s.learnedDependencies]).sort();}
 private build(s:Session):Opportunity{
  const props=this.conditions(s),keys=unique(props.map(p=>p.claim.key)).sort();
  const desired:Partial<Record<'initiator'|'responder',DesiredTally>>={};
  for(const p of this.standing(s).filter(p=>p.claim.desired&&p.result!==undefined)){
   const role=p.sender===s.initiator?'initiator':'responder',t=desired[role]??={asked:0,compatible:0,conditionally_compatible:0};
   t.asked++;if(p.result==='compatible')t.compatible++;if(p.result==='conditionally_compatible')t.conditionally_compatible++;
  }
  return{...this.envelope('Opportunity',s),structure:s.purpose,evaluated_dimensions:keys.length,compatible_dimensions:keys.filter(k=>props.filter(p=>p.claim.key===k).every(p=>p.result==='compatible')).length,
   open_conditions:keys.filter(k=>props.some(p=>p.claim.key===k&&p.result==='conditionally_compatible')),contingent_on:this.contingencies(s),
   identity_status:{initiator:s.identity[s.initiator],responder:s.identity[s.initiator===this.id?s.peer:this.id]},...(Object.keys(desired).length?{desired}:{})};
 }
 qualify(id:string):boolean {return this.settle(this.session(id));}
 private settle(s:Session):boolean {
  if(['REQUESTED','CLOSED','HANDED_OFF'].includes(s.phase))return false;
  if(this.status(s)==='incompatible'){this.close(s,'incompatible');return false;}
  if(!s.qualified&&s.phase==='PROBING'&&!s.pending.size&&this.status(s)==='potentially_compatible'){
   s.qualified=true;s.phase='QUALIFIED';s.snapshot=this.build(s);this.note('qualified',{session_id:s.id,local:true});
   if(this.id===s.initiator){s.opportunity=clone(s.snapshot);this.send(s,s.opportunity);}return true;
  }return false;
 }
 opportunity(id:string):Opportunity {
  const s=this.session(id);this.ensure(s);
  if(this.id!==s.initiator)this.refuse('§14.6','Only initiator emits Opportunity');
  if(!s.opportunity)this.refuse('§§14.6,15.2','No qualified Opportunity');
  return clone(s.opportunity); // Inspection, never a second emission.
 }
 private answerAsk(s:Session,r:Ask,approval?:boolean){
  if(!this.canAnswer(s,r))return;
  const rec=s.incoming.get(r.request_id)!;
  if(this.interest.authority.PROBE==='approval_required'&&approval===undefined){rec.hold=true;this.note('held',{request_id:r.request_id,rule:'§16.3',wire_signal:'none'});return;}
  const results=r.claims.map(c=>{
   const p=s.propositions.get(propositionKey(s.peer,c.claim_id))!;let result:Result='declined';let requires:string[]=[];
   const cls=policyOf(this.interest,c.key,s.trust);
   if(this.interest.authority.PROBE!==false&&approval!==false&&(!identity(s.profile,c.key)||(this.interest.authority.INTRODUCE!==false&&this.hasGrant(s,this.id,'reveal_identity',c.key)))){
    // §10.3: no object may reflect a never attribute, not even as something withheld: it is answered as an attribute not held.
    if(cls==='never')result=coarsen(truthful(c,undefined,s.profile,{}),'session',r.allowed_results);
    else if(['provides','requires','conditional_on'].includes(c.key)&&!s.features.includes('dependency_primitives'))result='unknown';
    else if(!granularity(c,s.profile))result='declined';
    else if(!candidate(c,s.profile))result='declined';
    else {
     const external=this.options.evaluate?.(c,this.interest,s.received);
     const evaluate=(value:JSONValue|undefined)=>coarsen(truthful(c,held(s.profile,c.key,this.options.profileRole,value),s.profile,hierarchy(this.interest,s.profile,c.key)),this.options.coarsenEvaluationOnly===false&&cls==='evaluation_only'?'session':cls,r.allowed_results);
     const bits=s.profile.budget?.bits_per_attribute?.[c.key];
     if(bits!==undefined){
      if(this.options.budget){const decision=this.options.budget.decide(this.interest.id,c.key,this.options.budgetDomains?.[c.key],bits,h=>evaluate(h),()=>evaluate(valueOf(this.interest,c.key)),valueOf(this.interest,c.key));result=decision.result;if(decision.reason)this.note('budget',{request_id:r.request_id,claim_id:c.claim_id,reason:decision.reason});}
      else{result='declined';this.note('budget',{request_id:r.request_id,reason:'D07: durable budget unavailable'});}
     }else if(external){
      const base=truthful(c,held(s.profile,c.key,this.options.profileRole,valueOf(this.interest,c.key)),s.profile,hierarchy(this.interest,s.profile,c.key));
      const permitted:readonly Result[]=base==='compatible'?['compatible','conditionally_compatible','unknown','declined']:base==='incompatible'?['incompatible','unknown','declined']:RESULTS;
      if(!permitted.includes(external.result)){result='declined';this.note('evaluator_rejected',{request_id:r.request_id,claim_id:c.claim_id,rule:'§15.5'});}
      else{result=coarsen(external.result,cls,r.allowed_results);requires=result==='requires_disclosure'?(external.requires??[]):[];}
     }
     else result=evaluate(valueOf(this.interest,c.key));
    }
   }
   // A desired claim is not an entry condition (E-25): the disclosure it would need is not outstanding.
   p.result=result;p.requires=c.desired?[]:requires;return{claim_id:c.claim_id,key:c.key,result};
  });
  rec.terminal=true;rec.hold=false;
  const m:Answer={...this.envelope('CompatibilityResponse',s),request_ref:r.request_id,results,session_status:this.status(s),next:{permitted:this.permitted(s),requires:unique(results.flatMap(x=>s.propositions.get(propositionKey(s.peer,x.claim_id))!.requires))}};
  const contingent=this.ownContingencies(s);if(contingent.length)m.contingent_on=contingent;
  this.send(s,m);this.settle(s);
 }
 private answerDisclosure(s:Session,r:Disclose,force?:boolean){
  if(!this.canAnswer(s,r))return;
  const rec=s.incoming.get(r.request_id)!;
  let status:Disclosure['status']='declined';const level=this.interest.authority.DISCLOSE,key=r.attribute;
  const permitted=this.policyPermits(s,key,r.requested_surface,r),isIdentity=identity(s.profile,key);
  let verification_required:string[]|undefined;
  if(level!==false&&permitted!=='no'&&(!isIdentity||this.interest.authority.INTRODUCE!==false&&this.hasGrant(s,this.id,'reveal_identity',key))&&valueOf(this.interest,key)!==undefined&&force!==false){
   if((level==='approval_required'&&!this.approved(s,r,key))||permitted==='approval')status='pending_principal_approval';
   else if(permitted==='consent')status='declined';
   else {
    const cond=this.options.disclosureConditions?.[key];
    if(cond?.verification_required?.some(ref=>!this.verified.has(ref))){status='granted_if_verified';verification_required=cond.verification_required;rec.condition='verified';}
    else if(cond?.reciprocal&&!s.received.has(key)&&!(this.id===s.initiator&&cond.allowFirst!==false&&[...s.outgoing.values()].some(x=>x.message.type==='DisclosureRequest'&&x.message.attribute===key&&x.provisional))){status='granted_if_reciprocal';rec.condition='reciprocal';}
    else status='granted';
   }
  }
  if(rec.provisional&&!['granted','declined'].includes(status))return; // Only one provisional permitted.
  const m:Disclosure={...this.envelope('DisclosureResponse',s),request_ref:r.request_id,attribute:key,status};
  if(status==='granted'){m.value=clone(valueOf(this.interest,key)!);s.released.add(key);}
  if(verification_required)m.verification_required=verification_required;
  rec.provisional=!terminal(m);rec.terminal=terminal(m);
  if(rec.terminal)this.finishPending(s,r,s.peer,status==='granted');
  this.send(s,m);this.settle(s);
 }
 private answerConsent(s:Session,r:Consent,force?:boolean){
  if(!this.canAnswer(s,r))return;
  const rec=s.incoming.get(r.request_id)!;
  const level=this.interest.authority[r.action==='disclose_attributes'?'DISCLOSE':'INTRODUCE'];
  let status:Decision['status']='declined',scope:string[]=[];
  const attributes=r.action==='disclose_attributes'||r.action==='reveal_identity';
  const wrongIdentity=r.action!=='reveal_identity'&&r.scope.some(k=>identity(s.profile,k));
  if(level!==false&&!wrongIdentity&&!(r.action==='establish_direct_contact'&&r.scope.length)&&force!==false&&(r.action==='disclose_attributes'||s.qualified)){
   scope=attributes?r.scope.filter(k=>this.policyPermits(s,k,'session',r)!=='no'):r.scope;
   if(!attributes||scope.length){
    const needsApproval=(level==='approval_required'&&!this.approved(s,r))||scope.some(k=>attributes&&this.policyPermits(s,k,'session',r)==='approval');
    status=needsApproval?'pending_principal_approval':'granted';
   }
  }
  const m:Decision={...this.envelope('ConsentResponse',s),request_ref:r.request_id,status,granted_scope:status==='granted'?scope:[]};
  if(rec.provisional&&status==='pending_principal_approval')return;
  if(r.action==='reveal_identity')s.identity[this.id]=status;
  if(status==='granted')this.recordGrant(s,r,m,this.id,rec.approval===true||scope.every(k=>s.approvals.has(k)));
  rec.provisional=!terminal(m);rec.terminal=terminal(m);
  if(rec.terminal)this.finishPending(s,r,s.peer,status==='granted');
  this.send(s,m);this.settle(s);
 }
 private recordGrant(s:Session,r:Consent,m:Decision,issuer:string,principal:boolean){s.grants.push({issuer,action:r.action,scope:[...m.granted_scope],expires:Date.parse(m.expires_at),principal});}
 principalAnswers(id:string,granted:boolean,requestId?:string){
  const s=this.session(id);this.ensure(s);
  const rec=requestId?s.incoming.get(requestId):[...s.incoming.values()].reverse().find(r=>!r.terminal&&(r.provisional||r.hold));
  if(!rec||rec.terminal)this.refuse('§14','No outstanding Principal decision');
  if(!this.canAnswer(s,rec.message))return;
  rec.approval=granted;rec.hold=false;
  if(rec.message.type==='ConsentRequest')this.answerConsent(s,rec.message,granted);
  else if(rec.message.type==='DisclosureRequest')this.answerDisclosure(s,rec.message,granted);
  else if(rec.message.type==='CompatibilityRequest')this.answerAsk(s,rec.message,granted);
  else if(rec.message.type==='SessionOpen'){if(granted)this.acceptOpen(s,rec.message);else this.close(s,'declined',rec.message.request_id);}
 }
 releaseDisclosure(id:string,requestId:string){const s=this.session(id);this.ensure(s);const r=s.incoming.get(requestId);if(!r||r.message.type!=='DisclosureRequest')this.refuse('§14','No held disclosure');r.hold=false;this.answerDisclosure(s,r.message);}
 supplyCredential(id:string,reference:string,credential:unknown){
  const s=this.session(id);this.ensure(s);if(!this.options.verifyCredential?.(reference,credential))this.refuse('§20','Credential not verified');
  this.verified.add(reference);this.resumeConditions(s);
 }
 private resumeConditions(s:Session){for(const r of s.incoming.values())if(!r.terminal&&r.provisional&&r.message.type==='DisclosureRequest'&&r.condition)this.answerDisclosure(s,r.message);}
 private acceptOpen(s:Session,m:Open){
  if(!this.canAnswer(s,m))return;
  s.depth=(m.max_depth==='network'||this.options.maxDepth==='network')?'network':'session';
  s.features=m.features.filter(f=>(this.options.features??SUPPORTED_FEATURES).includes(f));s.phase='PROBING';s.incoming.get(m.request_id)!.terminal=true;
  const a:Accept={...this.envelope('SessionAccept',s),request_ref:m.request_id,responder:this.id,max_depth:this.options.maxDepth??'session',profile:s.profile.profile.id,features:s.features};this.send(s,a);
 }
 receive(from:string,input:unknown,opts:{hold?:boolean}={}){
  const m=clone(input) as Wire;let s=this.sessions.get(m?.session_id);
  try{
   const errors=validateWire(m,s?.profile??this.options.profile);if(errors.length)throw new Refusal('§16.3',errors.join('; '));
   if(s?.phase==='CLOSED'){this.note('ignored',{rule:'§17.2',reason:'closed',type:m.type});return;}
   if(Date.parse(m.expires_at)<=this.bus.now())throw new Refusal('§16.3','Expired message');
   if(m.type==='SessionOpen'){
    if(s)throw new Refusal('§14','Session already exists');
    const profile=this.profiles.get(m.profile);
    if(profile)this.checkBudget(profile); // §24.3: before anything is sent in reply.
    s=this.baseSession(m.session_id,from,from,m.purpose,profile??CORE,Date.parse(m.expires_at),m.max_depth);
    this.sessions.set(s.id,s);this.register(s,m,false);
    if(!profile||(m.projection_ref&&(!this.projections.get(m.projection_ref)?.active||this.projections.get(m.projection_ref)!.expires<=this.bus.now()))){this.close(s,'unsupported',m.request_id);return;}
    this.active();
    if(this.interest.authority.PROBE===false){this.close(s,'declined',m.request_id);return;}
    // PROBE approval for accepting the conversation is held locally as for claims.
    if(this.interest.authority.PROBE==='approval_required'){s.incoming.get(m.request_id)!.hold=true;this.note('held',{request_id:m.request_id,rule:'§16.3 / D18',wire_signal:'none'});return;}
    this.acceptOpen(s,m);return;
   }
   if(!s||s.peer!==from)throw new Refusal('§16.3','Unknown session or wrong authenticated endpoint');
   if(this.bus.now()>=s.expires){this.close(s,'expired');return;}
   if('request_id' in m&&(s.incoming.has(m.request_id)||s.outgoing.has(m.request_id)))throw new Refusal('§14','Duplicate request_id');
   if(m.type==='SessionClose'){
    if(m.request_ref&&!s.outgoing.has(m.request_ref))throw new Refusal('§14','Unknown close request_ref');
    this.finishClose(s,m.reason);return;
   }
   if(m.type==='SessionAccept'){
    const r=s.outgoing.get(m.request_ref);if(s.phase!=='REQUESTED'||!r||r.message.type!=='SessionOpen'||r.terminal||m.profile!==s.profile.profile.id)throw new Refusal('§14.1','Invalid acceptance');
    const open=r.message;if(m.features.some(f=>!open.features.includes(f)))throw new Refusal('§14.1','Invalid feature intersection');
    r.terminal=true;s.depth=s.depth==='network'||m.max_depth==='network'?'network':'session';s.features=m.features;s.expires=Math.min(s.expires,Date.parse(m.expires_at));s.phase='PROBING';return;
   }
   if(m.type==='CompatibilityRequest'){
    if(!allowedProbe.has(this.state(s)))throw new Refusal('§17.2','Claims in wrong phase');
    this.recordClaims(s,m,from);this.register(s,m,false);if(opts.hold){s.incoming.get(m.request_id)!.hold=true;this.note('held',{request_id:m.request_id,wire_signal:'none'});return;}
    this.answerAsk(s,m);return;
   }
   if(m.type==='DisclosureRequest'||m.type==='ConsentRequest'){
    if(m.type==='ConsentRequest'&&m.action!=='disclose_attributes'&&!s.qualified)throw new Refusal('§14.5','Consent action before qualification');
    this.startPending(s,m,from);this.register(s,m,false);if(opts.hold){s.incoming.get(m.request_id)!.hold=true;return;}
    if(m.type==='DisclosureRequest')this.answerDisclosure(s,m);else this.answerConsent(s,m);return;
   }
   if(['CompatibilityResponse','DisclosureResponse','ConsentResponse'].includes(m.type)){
    const response=m as Answer|Disclosure|Decision;const r=s.outgoing.get(response.request_ref);
    if(!r||r.terminal)throw new Refusal('§14','Unknown or discharged request_ref');
    const expected={CompatibilityRequest:'CompatibilityResponse',DisclosureRequest:'DisclosureResponse',ConsentRequest:'ConsentResponse',SessionOpen:'SessionAccept'}[r.message.type];
    if(response.type!==expected)throw new Refusal('§14','Response type mismatch');
    if(r.provisional&&!terminal(response))throw new Refusal('§14','Second provisional response');
    if(response.type==='CompatibilityResponse'&&r.message.type==='CompatibilityRequest'){
     const ask=r.message;
     if(response.results.length!==ask.claims.length||new Set(response.results.map(x=>x.claim_id)).size!==ask.claims.length||response.results.some(x=>!ask.claims.some(c=>c.claim_id===x.claim_id&&c.key===x.key)||!ask.allowed_results.includes(x.result)))throw new Refusal('§14.3','Results do not match claims');
     for(const x of response.results){const p=s.propositions.get(propositionKey(this.id,x.claim_id))!;p.result=x.result;p.requires=x.result==='requires_disclosure'?[...response.next.requires]:[];}
     for(const x of response.contingent_on??[])s.peerContingencies.add(x);
     if(from!==s.initiator)s.lastResponderStatus=response.session_status;
    }
    if(response.type==='DisclosureResponse'&&r.message.type==='DisclosureRequest'){
     if(response.attribute!==r.message.attribute)throw new Refusal('§14.4','Wrong attribute');
     if(response.status==='granted'){s.received.set(response.attribute,{value:clone(response.value!),retention:r.message.retention});if(response.attribute==='conditional_on'&&Array.isArray(response.value))for(const x of response.value)if(typeof x==='string')s.learnedDependencies.add(x);}
     if(terminal(response))this.finishPending(s,r.message,this.id,response.status==='granted');
    }
    if(response.type==='ConsentResponse'&&r.message.type==='ConsentRequest'){
     const consent=r.message;
     if(response.granted_scope.some(k=>!consent.scope.includes(k)))throw new Refusal('§14.5','Scope escalation');
     if(response.status==='granted')this.recordGrant(s,r.message,response,from,false);
     if(r.message.action==='reveal_identity')s.identity[from]=response.status;
     if(terminal(response))this.finishPending(s,r.message,this.id,response.status==='granted');
    }
    r.terminal=terminal(response);r.provisional=!r.terminal;this.resumeConditions(s);this.settle(s);return;
   }
   if(m.type==='Opportunity'){
    if(from!==s.initiator||s.opportunity||!s.qualified){this.close(s,'unspecified');return;}
    const own=this.build(s);
    const summary=(o:Opportunity)=>({structure:o.structure,evaluated_dimensions:o.evaluated_dimensions,compatible_dimensions:o.compatible_dimensions,open_conditions:[...o.open_conditions].sort(),contingent_on:[...o.contingent_on].sort(),identity_status:o.identity_status});
    // B knows its own contingencies, plus previously learned A contingencies.
    const ownSummary=summary(own),peerSummary=summary(m);
    const missing=ownSummary.contingent_on.some(c=>!peerSummary.contingent_on.includes(c));
    ownSummary.contingent_on=[];peerSummary.contingent_on=[];
    if(missing||canonical(ownSummary)!==canonical(peerSummary)){this.note('opportunity_mismatch',{rule:'§14.6'});this.close(s,'unspecified');return;}
    s.opportunity=clone(m);return;
   }
   if(m.type==='Handoff'){
    const target=this.targetRef(m.target);
    if(!['QUALIFIED','CONSENTED'].includes(this.state(s))||!this.hasGrant(s,this.id,'handoff',target)||!s.opportunity||canonical(m.contingent_on)!==canonical(s.opportunity.contingent_on)){this.close(s,'unsupported');return;}
    // 0.2 draft (E-16): a carried level counts only if its reference verifies; any other level is treated as absent, the Handoff stands, and the levels ignored are reported in the close that ends the handed-off session.
    const inForce=m.authorized_scope.filter(l=>{const ref=m.evidence?.[l];return ref!==undefined&&this.options.verifyEvidence?.(l,ref)===true;});
    const ignored=m.authorized_scope.filter(l=>!inForce.includes(l));
    s.phase='HANDED_OFF';s.handoffScope=inForce;this.note('handoff_received',{target,authority_in_force:inForce,authority_ignored:ignored});
    if(ignored.length)this.close(s,'completed',undefined,ignored);
    return;
   }
  }catch(e){
   if(e instanceof ConfigurationError)throw e; // Raised to the operator; nothing is sent.
   const rule=e instanceof Refusal?e.rule:'implementation';this.note('rejected',{type:m?.type,rule,message:e instanceof Error?e.message:String(e)});
   if(s&&s.phase!=='CLOSED')this.close(s,e instanceof Refusal&&e.message.includes('Expired')?'expired':'unsupported',('request_id' in (m??{}))?(m as Request).request_id:undefined);
   else if(m?.session_id&&m?.type!=='SessionClose'){
    const close:Wire={type:'SessionClose',version:'gidp/0.2',session_id:m.session_id,expires_at:new Date(this.bus.now()+300000).toISOString(),reason:'unsupported',...('request_id' in m?{request_ref:m.request_id}:{})};this.bus.send(this.id,from,close);
   }
  }
 }
 // §24.3: every budgeted attribute must hold a value of the declared model before any session under the profile sends anything; checked per claim, whether a session goes on would depend on the value.
 private checkBudget(profile:Profile){
  if(!this.options.budget)return; // Without a durable store every budgeted claim is declined, whatever the value.
  for(const key of Object.keys(profile.budget?.bits_per_attribute??{})){
   const v=valueOf(this.interest,key),domain=this.options.budgetDomains?.[key];
   if(v===undefined||!domain?.some(h=>canonical(h)===canonical(v)))throw new ConfigurationError(`§24.3: ${key}: the Standing Interest holds ${v===undefined?'no value':'a value'} the budget of ${profile.profile.id} cannot model`);
  }
 }
 private targetRef(target:Handoff['target']):string {return target.kind==='protocol'?target.protocol_ref??'':`binding:${target.kind}`;}
 handoff(id:string,target:Handoff['target'],opts:{authorized_scope?:Level[];approved?:boolean;requires_principal_presence?:boolean}={}):Handoff{
  const s=this.session(id);this.ensure(s);
  if(!['QUALIFIED','CONSENTED'].includes(this.state(s))||!s.opportunity)this.refuse('§17.2','Handoff requires qualified Opportunity');
  if(!this.hasGrant(s,s.peer,'handoff',this.targetRef(target)))this.refuse('§14.7','No peer handoff consent for target');
  if(this.interest.authority.INTRODUCE===false||(this.interest.authority.INTRODUCE==='approval_required'&&!opts.approved))this.refuse('§16','Local INTRODUCE needs approval');
  const scope=opts.authorized_scope??[];
  const evidence:Partial<Record<Level,string>>={};
  for(const l of scope){const e=this.options.evidence?.(l);if(l==='COMMIT'||this.interest.authority[l]!==true||!e?.verify())this.refuse('§16.2','Transferred authority is absent or unevidenced');evidence[l]=e!.ref;}
  const m:Handoff={...this.envelope('Handoff',s),target,authorized_scope:scope,...(scope.length?{evidence}:{}),requires_principal_presence:opts.requires_principal_presence??true,contingent_on:[...s.opportunity.contingent_on]};
  this.validate(s,m);
  s.handedValues=Object.fromEntries([...s.received].filter(([,v])=>v.retention==='until_handoff').map(([k,v])=>[k,clone(v.value)]));
  s.phase='HANDED_OFF';this.send(s,m);this.close(s,'completed');return m;
 }
 close(s:Session| string,reason:CloseReason='unspecified',request_ref?:string,ignored_scope?:Level[]){
  if(typeof s==='string')s=this.session(s);if(s.phase==='CLOSED')return;
  const m:Wire={...this.envelope('SessionClose',s),expires_at:new Date(this.bus.now()+300000).toISOString(),reason,...(request_ref?{request_ref}:{}),...(ignored_scope?.length?{ignored_scope}:{})};
  this.validate(s,m);
  this.finishClose(s,reason);this.send(s,m);
 }
 private finishClose(s:Session,reason:CloseReason){s.phase='CLOSED';s.closeReason=reason;s.pending.clear();for(const [,v] of s.incoming)v.terminal=true;for(const [,v] of s.outgoing)v.terminal=true;for(const [k,v] of s.received)if(v.retention==='session_only'||v.retention==='until_handoff')s.received.delete(k);s.grants=[];}
 tick(){
  if(this.interest.state==='ACTIVE'&&this.bus.now()>=Date.parse(this.interest.validity.expires_at))this.changeState('EXPIRED');
  for(const s of this.sessions.values()){
   if(s.phase==='CLOSED')continue;
   if(this.bus.now()>=s.expires){this.close(s,'expired');continue;}
   for(const rec of s.incoming.values())if(!rec.terminal&&Date.parse(rec.message.expires_at)<=this.bus.now()){
    if(rec.message.type==='CompatibilityRequest'&&rec.hold){rec.terminal=true;rec.hold=false;this.note('expired_ask',{request_id:rec.message.request_id,rule:'§§14,16.3',response:'none'});}
    else if(rec.message.type==='DisclosureRequest'||rec.message.type==='ConsentRequest'){
     // Timer fires at deadline in simulated time; no value may leave after expiry.
     this.close(s,'expired',rec.message.request_id);break;
    }
   }
   for(const rec of s.outgoing.values())if(!rec.terminal&&rec.message.type==='CompatibilityRequest'&&Date.parse(rec.message.expires_at)<=this.bus.now()){rec.terminal=true;this.note('expired_ask',{request_id:rec.message.request_id,response:'none'});}
  }
 }
 changeState(state:Interest['state'],continueUnder?:Interest){
  const old=this.interest;old.state=state;
  if(state!=='ACTIVE'){for(const p of this.projections.values())p.active=false;for(const s of this.sessions.values())if(s.phase!=='CLOSED'){if(continueUnder&&state==='SUPERSEDED'){this.interest=continueUnder;this.note('superseded_session',{session_id:s.id,version:continueUnder.version});}else this.close(s,'unspecified');}}
  if(state!=='ACTIVE')for(const withdraw of this.withdrawers)withdraw();
 }
 observe(id:string){const s=this.session(id);return{state:this.state(s),phase:s.phase,session_status:this.status(s),qualified_locally:s.qualified,close_reason:s.closeReason??null,pending:[...s.pending.values()],propositions:this.standing(s).map(p=>({direction:p.sender,claim_id:p.claim.claim_id,key:p.claim.key,result:p.result??'unanswered'})),opportunity_present:!!s.opportunity};}
}
