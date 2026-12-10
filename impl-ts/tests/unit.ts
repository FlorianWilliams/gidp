import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {MemoryLink} from '../src/memory.ts';
import {BudgetStore} from '../src/budget.ts';
import {MemoryProvider} from '../src/provider.ts';
import {validateWire} from '../src/schema.ts';
import {truthful,granularity,candidate} from '../src/evaluate.ts';
import {CORE,makeInterest} from '../src/types.ts';
import type {Fixture,Wire,Profile} from '../src/types.ts';
import type {AgentOptions} from '../src/agent.ts';
const tests:{name:string;fn:()=>void}[]=[];
const test=(name:string,fn:()=>void)=>tests.push({name,fn});
const grants={PROBE:true,DISCLOSE:true,INTRODUCE:true,COMMIT:false} as const;
function pair(a:Fixture={},b:Fixture={},ao:AgentOptions={},bo:AgentOptions={}){
 const bus=new MemoryLink();const A=bus.add('A',{...a,authority:{...grants,...a.authority}},ao),B=bus.add('B',{...b,authority:{...grants,...b.authority}},bo);
 const id=A.open('B',{purpose:'screening'});bus.flush();return{bus,A,B,id};
}
const compatible=(key='x',value:any='yes')=>({key,operator:'equals',value});
const messages=(bus:MemoryLink,type:string)=>bus.events.filter(e=>e.message?.type===type).map(e=>e.message as any);
test('§14 required fields stricter than supplied schemas',()=>{
 assert(validateWire({type:'ConsentRequest',version:'gidp/0.2',session_id:'s',request_id:'r',expires_at:'2027-01-01T00:00:00Z',action:'handoff'}).some(x=>x.includes('scope')));
});
test('§16 authorities do not inherit',()=>{assert.equal(makeInterest('x').authority.PROBE,false);assert.throws(()=>makeInterest('x',{authority:{COMMIT:true}}));});
test('§§14.6,15.2 one Opportunity automatically on positive response',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});A.ask(id,[compatible()]);bus.flush();
 assert.equal(A.observe(id).state,'QUALIFIED');assert.equal(B.observe(id).state,'QUALIFIED');assert.equal(messages(bus,'Opportunity').length,1);
 A.ask(id,[compatible()]);bus.flush();assert.equal(messages(bus,'Opportunity').length,1);assert.equal(A.opportunity(id).evaluated_dimensions,1);
});
test('§15.2 all conditional results cannot qualify',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'yes'}});A.ask(id,[compatible()]);bus.flush();assert.equal(A.observe(id).session_status,'open');assert.equal(messages(bus,'Opportunity').length,0);
});
test('§14.2 supersedes removes a proposition, key equality does not',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});
 A.ask(id,[{claim_id:'old',...compatible('missing')},compatible()]);bus.flush();
 A.ask(id,[compatible()]);bus.flush();assert.equal(messages(bus,'Opportunity').length,0);
 A.ask(id,[{...compatible(),supersedes:['old']}]);bus.flush();assert.equal(messages(bus,'Opportunity').length,1);
});
test('§14.2 opposite directions can reuse a claim_id',()=>{
 const {A,B,bus,id}=pair({conditions:{x:'yes'},policy:{x:'session'}},{conditions:{x:'yes'},policy:{x:'session'},required_dimensions:['x','z']});
 A.ask(id,[{claim_id:'same',...compatible()}]);bus.flush();B.ask(id,[{claim_id:'same',...compatible()}]);bus.flush();assert.equal(A.observe(id).propositions.length,2);
});
test('§15.5 known incompatibility closes even with restricted allowed_results',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'no'},policy:{x:'session'}});A.ask(id,[compatible()],{allowed_results:['conditionally_compatible','declined']});bus.flush();assert.equal(messages(bus,'CompatibilityResponse')[0].results[0].result,'declined');assert.equal(messages(bus,'Opportunity').length,0);
 A.ask(id,[compatible()]);bus.flush();assert.equal(A.observe(id).state,'CLOSED');assert.equal(A.observe(id).session_status,'incompatible');assert.throws(()=>A.ask(id,[compatible()]));
});
test('§10.3 never does not evaluate or reflect dependency',()=>{
 // 0.2: answered as an attribute not held, so that the answer does not tell the key exists.
 const {A,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'never'},conditional_on:['secret'],conditional_on_policy:'never'});A.ask(id,[compatible()]);bus.flush();const r=messages(bus,'CompatibilityResponse')[0];assert.equal(r.results[0].result,'unknown');assert.equal(r.contingent_on,undefined);
});
test('§14.2 shape mismatch returns unknown',()=>{assert.equal(truthful({claim_id:'c',key:'x',operator:'overlaps',value:{min:0,max:1}},['label'],CORE),'unknown');});
test('§14.2 hierarchy is asymmetric under core',()=>{
 const c={claim_id:'c',key:'g',operator:'intersects',value:['city']};assert.equal(truthful(c,['country'],CORE,{city:'country'}),'unknown');assert.equal(truthful({...c,value:['country']},['city'],CORE,{city:'country'}),'compatible');
});
test('§10.6 identity paths remain closed before qualification',()=>{
 const {A,bus,id}=pair({}, {conditions:{principal_identity:'Name'},policy:{principal_identity:'session'}});
 assert.throws(()=>A.requestConsent(id,'reveal_identity',['principal_identity']));
 A.requestConsent(id,'disclose_attributes',['principal_identity']);bus.flush();assert.equal(messages(bus,'ConsentResponse')[0].status,'declined');
 A.ask(id,[compatible('principal_identity','Name')]);bus.flush();assert.equal(messages(bus,'CompatibilityResponse')[0].results[0].result,'declined');
 A.requestDisclosure(id,'principal_identity','identity');bus.flush();assert.equal(messages(bus,'DisclosureResponse')[0].status,'declined');
});
test('§§14,14.5 provisional and terminal consent use same request_ref',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes',principal_identity:'Name'},policy:{x:'session',principal_identity:'session/principal_approval'}});
 A.ask(id,[compatible()]);bus.flush();const r=A.requestConsent(id,'reveal_identity',['principal_identity']);bus.flush();assert.equal(A.observe(id).state,'CONSENT_PENDING');
 B.principalAnswers(id,true);bus.flush();const replies=messages(bus,'ConsentResponse');assert.equal(replies.length,2);assert(replies.every(m=>m.request_ref===r.request_id));assert.equal(A.observe(id).state,'CONSENTED');
 A.requestDisclosure(id,'principal_identity','identity');bus.flush();assert.equal(messages(bus,'DisclosureResponse').at(-1).value,'Name');assert.equal(A.opportunity(id).identity_status.responder,'not_requested');
});
test('§16.3 late approval rechecks changed authority',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session/principal_approval'}});
 A.requestConsent(id,'disclose_attributes',['x']);bus.flush();B.interest.authority.DISCLOSE=false;B.principalAnswers(id,true);bus.flush();assert.equal(messages(bus,'ConsentResponse').at(-1).status,'declined');assert.equal(A.observe(id).state,'PROBING');
});
test('§16.3 depth check precedes approval; network audience persists',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'yes',n:'net'},policy:{x:'session/principal_approval',n:'network'}},{},{maxDepth:'network'});
 A.requestDisclosure(id,'x','test');bus.flush();A.requestDisclosure(id,'n','test');bus.flush();assert(messages(bus,'DisclosureResponse').every(r=>r.status==='declined'));
});
test('§17.2 pending wait blocks qualification and refresh needs a response',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});
 bus.configureNext('A','DisclosureRequest',{hold:true});const d=A.requestDisclosure(id,'x','test');bus.flush();A.ask(id,[compatible()]);bus.flush();assert.equal(A.observe(id).session_status,'open');assert.equal(messages(bus,'Opportunity').length,0);
 B.releaseDisclosure(id,d.request_id);bus.flush();assert.equal(A.observe(id).session_status,'open');
 A.ask(id,[compatible()]);bus.flush();assert.equal(messages(bus,'Opportunity').length,1);assert.equal(B.observe(id).state,'QUALIFIED');
});
test('§17.2 incompatible during wait closes immediately',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'no'},policy:{x:'session'}});bus.configureNext('A','DisclosureRequest',{hold:true});A.requestDisclosure(id,'x','test');bus.flush();A.ask(id,[compatible()]);bus.flush();assert.equal(A.observe(id).state,'CLOSED');
});
test('§16.2 E-16 an unverified level is treated as absent, the handoff stands, and the recipient reports it',()=>{
 for(const verified of [false,true]){
  const evidence=()=>({ref:'mandate:1',verify:()=>true});
  const {A,B,bus,id}=pair({authority:{NEGOTIATE_NONBINDING:true}},{conditions:{x:'yes'},policy:{x:'session'}},{evidence},verified?{verifyEvidence:(_l,ref)=>ref==='mandate:1'}:{});
  A.ask(id,[compatible()]);bus.flush();A.requestConsent(id,'handoff',['target']);bus.flush();
  const h=A.handoff(id,{kind:'protocol',protocol_ref:'target'},{authorized_scope:['NEGOTIATE_NONBINDING']});bus.flush();
  assert.deepEqual(h.evidence,{NEGOTIATE_NONBINDING:'mandate:1'});
  const closes=messages(bus,'SessionClose') as any[];
  assert.ok(!closes.some(c=>c.reason==='unsupported'));
  const fromB=closes.filter(c=>c.ignored_scope);
  if(verified)assert.equal(fromB.length,0);else{assert.equal(fromB.length,1);assert.deepEqual(fromB[0].ignored_scope,['NEGOTIATE_NONBINDING']);assert.equal(fromB[0].reason,'completed');}
  void B;
 }
});
test('no profile-specific code: renaming the profile and its joint predicate changes nothing on the wire',()=>{
 const base=JSON.parse(readFileSync(new URL('../../profiles/co-investment-0.1.profile.json',import.meta.url),'utf8')) as Profile;
 const renamed=JSON.parse(JSON.stringify(base)) as Profile;
 (renamed.profile as any).id='example.profile.renamed';
 for(const j of renamed.qualification.joint_predicates??[])(j as any).name='renamed_'+j.name;
 const domains:Record<string,any[]>={ticket_eur:[{min:10000,max:49999},{min:50000,max:499999},{min:100000,max:999999},{min:1000000,max:2499999}],lead_commitment_eur:[0,1000000,2500000,5000000]};
 const run=(profile:Profile,hierarchy:boolean)=>{
  const fx=(ticket:any):Fixture=>({conditions:{sector:['ai_infrastructure'],geography:['europe'],ticket_eur:ticket,lead_commitment_eur:1000000,stage:'seed'},
   policy:{sector:'discovery',geography:'discovery',stage:'discovery',ticket_eur:'evaluation_only',lead_commitment_eur:'evaluation_only'},
   authority:{PROBE:true,DISCLOSE:true,INTRODUCE:true,COMMIT:false},...(hierarchy?{hierarchies:{geography:{france:'europe'}}}:{})});
  const dir=mkdtempSync(join(tmpdir(),'gidp-rename-'));
  const bus=new MemoryLink();const opts={profile,budget:new BudgetStore(join(dir,'l.json')),budgetDomains:domains,coarsenEvaluationOnly:false};
  const A=bus.add('A',fx({min:50000,max:499999}),{...opts,profileRole:'follower'}),B=bus.add('B',fx({min:100000,max:999999}),{...opts,profileRole:'round'});
  const id=A.open('B',{purpose:'co_investment'});bus.flush();
  const qs=()=>[{key:'sector',operator:'intersects',value:['ai_infrastructure']},{key:'geography',operator:'intersects',value:['france']},{key:'stage',operator:'equals',value:'seed'},{key:'ticket_eur',operator:'compatible_with',value:250000},{key:'lead_commitment_eur',operator:'overlaps',value:{min:0,max:2499999}}];
  const step=(f:()=>void)=>{try{f();}catch(e){if(!(e instanceof Error)||e.message!=='Terminal session')throw e;}bus.flush();};
  step(()=>A.ask(id,qs()));step(()=>B.ask(id,qs()));step(()=>A.ask(id,[{key:'stage',operator:'equals',value:'seed'}]));
  const results=(messages(bus,'CompatibilityResponse') as any[]).map(m=>m.results.map((r:any)=>r.result));
  return {results,A:A.observe(id).state,B:B.observe(id).state};
 };
 for(const hierarchy of [true,false])assert.deepEqual(run(renamed,hierarchy),run(base,hierarchy));
 assert.equal(run(base,true).A,'QUALIFIED');
});
test('lattice: a band is a union of whole cells, for a width and for declared edges (P-05, E-18)',()=>{
 const width={budget:{granularity:{x:{min_bucket_width:10}}}} as any, edges={budget:{granularity:{x:{edges:[0,10,30,100]}}}} as any;
 const band=(min:number,max:number)=>({key:'x',operator:'overlaps',value:{min,max}});
 for(const [p,ok,bad] of [[width,[[0,9],[10,49],[20,29]],[[0,10],[10,50],[5,9],[0,8]]],[edges,[[0,9],[10,29],[0,99],[30,99]],[[0,10],[10,30],[0,29.5],[10,19]]]] as const){
  for(const [a,b] of ok)assert.equal(granularity(band(a,b) as any,p),true,`${a}-${b}`);
  for(const [a,b] of bad)assert.equal(granularity(band(a,b) as any,p),false,`${a}-${b}`);
 }
 assert.equal(granularity({key:'x',operator:'compatible_with',value:30} as any,edges),true);
 assert.equal(granularity({key:'x',operator:'compatible_with',value:31} as any,edges),false);
});
test('E-24: a point predicate is asked only at the candidates its manifest declares',()=>{
 const p=JSON.parse(readFileSync(new URL('../../profiles/recruiting-0.1.profile.json',import.meta.url),'utf8')) as Profile;
 const w=p.qualification.joint_predicates![0]!.wire!;const listed=new Set(w.candidates);
 const edges=(p.budget!.granularity![w.key] as {edges:number[]}).edges;
 for(const x of edges)assert.equal(candidate({claim_id:'c',key:w.key,operator:w.operator,value:x} as any,p),listed.has(x),String(x));
 // Another operator on the same key is not the predicate.
 assert.equal(candidate({claim_id:'c',key:w.key,operator:'overlaps',value:{min:30000,max:39999}} as any,p),true);
 // Without declared candidates, every amount stays askable.
 const open=JSON.parse(JSON.stringify(p));delete open.qualification.joint_predicates[0].wire.candidates;
 for(const x of edges)assert.equal(candidate({claim_id:'c',key:w.key,operator:w.operator,value:x} as any,open),true);
});
test('E-25: a desired claim counts only in the Opportunity tally, for every held set and every split',()=>{
 const skills=['python','sql','go','rust'];const subsets=skills.reduce<string[][]>((acc,x)=>acc.concat(acc.map(s=>[...s,x])),[[]]);
 for(const held of subsets)for(const desired of subsets){
  const bus=new MemoryLink();
  const A=bus.add('A',{authority:grants},{}),B=bus.add('B',{conditions:{role:'eng',skills:held},policy:{role:'session',skills:'session'},authority:grants},{});
  const id=A.open('B',{purpose:'screening',features:['desired_claims']});bus.flush();
  try{A.ask(id,[{key:'role',operator:'equals',value:'eng'},...skills.map(k=>({key:'skills',operator:'intersects',value:[k],...(desired.includes(k)?{desired:true}:{})}))]);}catch(e){if(!(e instanceof Error)||e.message!=='Terminal session')throw e;}
  bus.flush();A.qualify(id);bus.flush();
  const missing=skills.some(k=>!desired.includes(k)&&!held.includes(k)),c=`${held}|${desired}`;
  const results=(messages(bus,'CompatibilityResponse')[0] as any).results.map((r:any)=>r.result);
  assert.deepEqual(results,['compatible',...skills.map(k=>held.includes(k)?'compatible':'incompatible')],c);
  const opportunity=messages(bus,'Opportunity')[0] as any;
  if(missing){assert.equal(opportunity,undefined,c);continue;}
  assert.equal(A.observe(id).state,'QUALIFIED',c);
  const met=desired.filter(k=>held.includes(k)).length;
  assert.deepEqual(opportunity.desired,desired.length?{initiator:{asked:desired.length,compatible:met,conditionally_compatible:0}}:undefined,c);
 }
 // Without the feature, the sender refuses to mark a claim desired.
 const {A,id}=pair({},{conditions:{skills:['go']},policy:{skills:'session'}});
 assert.throws(()=>A.ask(id,[{key:'skills',operator:'intersects',value:['go'],desired:true}]));
});
test('§14.7 handoff requires action and target-specific consent',()=>{
 const {A,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});A.ask(id,[compatible()]);bus.flush();
 assert.throws(()=>A.handoff(id,{kind:'protocol',protocol_ref:'target'}));A.requestConsent(id,'handoff',['target']);bus.flush();assert.throws(()=>A.handoff(id,{kind:'protocol',protocol_ref:'other'}));A.handoff(id,{kind:'protocol',protocol_ref:'target'});bus.flush();assert.equal(A.observe(id).close_reason,'completed');assert.equal(messages(bus,'Handoff').length,1);
});
test('§14.6 both sides carry their undisclosed contingency',()=>{
 const {A,B,bus,id}=pair({conditional_on:['outside_A']},{conditions:{x:'yes'},policy:{x:'session'},conditional_on:['outside_B']});A.ask(id,[compatible()]);bus.flush();assert.deepEqual(A.opportunity(id).contingent_on,['undisclosed']);assert.equal(B.observe(id).state,'QUALIFIED');
});
test('§14.4 reciprocal exchange initiator releases first',()=>{
 const conditions={x:'yes'},policy={x:'session'} as const,opts={disclosureConditions:{x:{reciprocal:true}}};
 const {A,B,bus,id}=pair({conditions,policy},{conditions,policy},opts,opts);A.requestDisclosure(id,'x','test');bus.flush();B.requestDisclosure(id,'x','test');bus.flush();
 const grants=bus.events.filter(e=>e.message?.type==='DisclosureResponse'&&e.message.status==='granted');assert.deepEqual(grants.map(e=>e.from),['A','B']);assert.equal(A.observe(id).state,'PROBING');
});
test('§14.4 verified condition terminates without duplicate request',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}},{},{disclosureConditions:{x:{verification_required:['credential:member']}},verifyCredential:(r,c)=>c==='valid'});
 const request=A.requestDisclosure(id,'x','test');bus.flush();assert.equal(messages(bus,'DisclosureResponse')[0].status,'granted_if_verified');B.supplyCredential(id,'credential:member','valid');bus.flush();assert.equal(messages(bus,'DisclosureResponse').at(-1).status,'granted');assert.equal(messages(bus,'DisclosureResponse').at(-1).request_ref,request.request_id);
});
test('§§14,16.3 held PROBE expires without a response',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});B.interest.authority.PROBE='approval_required';A.ask(id,[compatible()]);bus.flush();bus.advance(300001);assert.equal(messages(bus,'CompatibilityResponse').length,0);assert.equal(A.observe(id).session_status,'open');
});
test('0.2 draft: an expired unanswered claim may be superseded by its sender, a live one may not',()=>{
 for(const expire of [false,true]){
  const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'}});B.interest.authority.PROBE='approval_required';
  A.ask(id,[{...compatible(),claim_id:'c1'}]);bus.flush();
  if(expire)bus.advance(300001);
  const again=()=>A.ask(id,[{...compatible(),claim_id:'c2',supersedes:['c1']}]);
  if(!expire){assert.throws(again);continue;}
  B.interest.authority.PROBE=true;again();bus.flush();
  const props=A.observe(id).propositions;
  assert.deepEqual(props.map(p=>[p.claim_id,p.result]),[['c2','compatible']]);
  assert.notEqual(B.observe(id).state,'CLOSED');
 }
});
test('§16.3 conditional PROBE holds SessionOpen under D18',()=>{
 const {A,B,bus,id}=pair({}, {authority:{PROBE:'approval_required'}});assert.equal(A.observe(id).state,'REQUESTED');B.principalAnswers(id,true);bus.flush();assert.equal(A.observe(id).state,'PROBING');
});
test('§24.3 ledger survives reopening and enforces worst case',()=>{
 const path=join(mkdtempSync(join(tmpdir(),'gidp-test-')),'ledger.json'),domain=[0,1,2,3];
 const store=new BudgetStore(path);assert.equal(store.decide('stable','x',domain,1,h=>Number(h)>=2?'compatible':'incompatible',()=> 'compatible').result,'compatible');
 const reopened=new BudgetStore(path);assert.equal(reopened.decide('stable','x',domain,1,h=>Number(h)>=3?'compatible':'incompatible',()=> 'compatible').result,'declined');
 writeFileSync(path+'.lock','');assert.equal(reopened.decide('stable','x',domain,1,()=> 'compatible',()=> 'compatible').result,'declined');
});
test('§§12.2,17.1 provider withdraws on revocation',()=>{
 const bus=new MemoryLink(),A=bus.add('A',{policy:{categories:'discovery'}},{},true),provider=new MemoryProvider('p',()=>bus.now());const ref=provider.publish(A,{categories:['co_investment']},'2026-10-03T12:00:00Z');assert.equal(provider.query(A,{categories:['co_investment']}).length,1);A.changeState('REVOKED');assert.equal(provider.query(A,{categories:['co_investment']}).length,0);assert.equal(A.projections.get(ref)?.active,false);
});
test('§10.7 recording binding does not promise session_only',()=>{const {A,id}=pair();assert.throws(()=>A.requestDisclosure(id,'x','test',{retention:'session_only'}));});
test('§14.6 received Opportunity with missing known contingency closes',()=>{
 const {A,B,bus,id}=pair({}, {conditions:{x:'yes'},policy:{x:'session'},conditional_on:['lead']});bus.configureNext('A','Opportunity',{blocked:true});A.ask(id,[compatible()]);bus.flush();const op=A.opportunity(id);op.contingent_on=[];bus.inject('A','B',op);assert.equal(B.observe(id).close_reason,'unspecified');
});

let failed=0;for(const t of tests){try{t.fn();console.log('PASS',t.name);}catch(e){failed++;console.error('FAIL',t.name,e);}}
console.log(JSON.stringify({tests:tests.length,passed:tests.length-failed,failed}));if(failed)process.exitCode=1;
