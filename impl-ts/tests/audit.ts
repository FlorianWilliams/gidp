// Written after the blind scenarios: regression tests, not additional blind evidence.
import assert from 'node:assert/strict';
import {MemoryLink} from '../src/memory.ts';
import {MemoryIndex,MemoryProvider} from '../src/provider.ts';
import {clone,RESULTS} from '../src/types.ts';
import type {Fixture,Projection,Result} from '../src/types.ts';
import type {AgentOptions} from '../src/agent.ts';

const tests:{name:string;fn:()=>void}[]=[];
const test=(name:string,fn:()=>void)=>tests.push({name,fn});
const authority={PROBE:true,DISCLOSE:true,INTRODUCE:true,SEARCH:true,PUBLISH_PROJECTION:true,COMMIT:false} as const;
function pair(a:Fixture={},b:Fixture={},options:AgentOptions={},record=true){
 const bus=new MemoryLink(record);
 const A=bus.add('A',{...a,authority:{...authority,...a.authority}}),B=bus.add('B',{...b,authority:{...authority,...b.authority}},options);
 const id=A.open('B',{purpose:'audit'});bus.flush();return{bus,A,B,id};
}
const messages=(bus:MemoryLink,type:string)=>bus.events.flatMap(e=>e.message?.type===type?[e.message as any]:[]);
const positive={conditions:{x:'yes'},policy:{x:'session'}} as const;
const qualify=(p:ReturnType<typeof pair>)=>{p.A.ask(p.id,[{key:'x',operator:'equals',value:'yes'}]);p.bus.flush();};
const skipTimer=(bus:MemoryLink)=>{const next=bus.now()+300001;bus.now=()=>next;};

test('R04 all four private dependency lists are guarded before transmission',()=>{
 for(const key of ['conditional_on','provides','requires','excludes'] as const){
  const p=pair({[key]:['LOCAL_DEPENDENCY']});
  assert.throws(()=>p.A.ask(p.id,[{key,operator:'intersects',value:['LOCAL_DEPENDENCY']}]),/private/);
  assert.equal(messages(p.bus,'CompatibilityRequest').length,0);
 }
});
test('R05 current INTRODUCE refusal blocks previously consented identity confirmation',()=>{
 const p=pair({}, {conditions:{x:'yes',principal_identity:'Person'},policy:{x:'session',principal_identity:'session'}});qualify(p);
 p.A.requestConsent(p.id,'reveal_identity',['principal_identity']);p.bus.flush();p.B.interest.authority.INTRODUCE=false;
 p.A.ask(p.id,[{key:'principal_identity',operator:'equals',value:'Person'}]);p.bus.flush();
 assert.equal(messages(p.bus,'CompatibilityResponse').at(-1).results[0].result,'declined');
});
test('R06 late credential cannot release a value when timer delivery is delayed',()=>{
 const p=pair({},positive,{disclosureConditions:{x:{verification_required:['credential']}},verifyCredential:()=>true});
 const r=p.A.requestDisclosure(p.id,'x','audit');p.bus.flush();skipTimer(p.bus);p.B.supplyCredential(p.id,'credential',{});p.bus.flush();
 assert.deepEqual(messages(p.bus,'DisclosureResponse').map(m=>m.status),['granted_if_verified']);
 assert.equal(messages(p.bus,'SessionClose').at(-1).request_ref,r.request_id);assert.equal(p.A.observe(p.id).close_reason,'expired');
});
test('R06 late held disclosure closes expired without sending a value',()=>{
 const p=pair({},positive);p.bus.configureNext('A','DisclosureRequest',{hold:true});
 const r=p.A.requestDisclosure(p.id,'x','audit');p.bus.flush();skipTimer(p.bus);p.B.releaseDisclosure(p.id,r.request_id);p.bus.flush();
 assert.equal(messages(p.bus,'DisclosureResponse').length,0);assert.equal(p.A.observe(p.id).close_reason,'expired');
});
test('R06 late Principal consent cannot create a grant without a timer tick',()=>{
 const p=pair({}, {conditions:{x:'yes'},policy:{x:'session/principal_approval'}});
 p.A.requestConsent(p.id,'disclose_attributes',['x']);p.bus.flush();skipTimer(p.bus);p.B.principalAnswers(p.id,true);p.bus.flush();
 assert.deepEqual(messages(p.bus,'ConsentResponse').map(m=>m.status),['pending_principal_approval']);assert.equal(p.B.session(p.id).grants.length,0);assert.equal(p.A.observe(p.id).close_reason,'expired');
});
test('R06 late held PROBE cannot turn approval into a compatibility answer',()=>{
 const p=pair({},positive);p.B.interest.authority.PROBE='approval_required';p.A.ask(p.id,[{key:'x',operator:'equals',value:'yes'}]);p.bus.flush();
 skipTimer(p.bus);p.B.principalAnswers(p.id,true);p.bus.flush();assert.equal(messages(p.bus,'CompatibilityResponse').length,0);assert.equal(p.A.observe(p.id).close_reason,'expired');
});
test('R07 invalid SessionOpen leaves no new session or wire object',()=>{
 const bus=new MemoryLink(),A=bus.add('A',{authority});assert.throws(()=>A.open('B',{purpose:undefined as any}));assert.equal(A.sessions.size,0);assert.equal(messages(bus,'SessionOpen').length,0);
});
test('R07 invalid disclosure and consent leave both pending lanes untouched',()=>{
 const p=pair();const requests=p.A.session(p.id).outgoing.size;
 assert.throws(()=>p.A.requestDisclosure(p.id,'x',undefined as any));
 assert.throws(()=>p.A.requestConsent(p.id,'disclose_attributes',undefined as any));
 assert.equal(p.A.observe(p.id).state,'PROBING');assert.equal(p.A.session(p.id).outgoing.size,requests);assert.equal(p.A.session(p.id).pending.size,0);
});
test('R07 invalid Handoff does not consume consent or change the phase',()=>{
 const p=pair({},positive);qualify(p);p.A.requestConsent(p.id,'handoff',['target']);p.bus.flush();
 const before=p.A.observe(p.id).state;
 assert.throws(()=>p.A.handoff(p.id,{kind:'protocol',protocol_ref:'target'},{requires_principal_presence:'invalid' as any}));
 assert.equal(p.A.observe(p.id).state,before);assert.equal(p.A.session(p.id).handedValues,undefined);assert.equal(messages(p.bus,'Handoff').length,0);
 p.A.handoff(p.id,{kind:'protocol',protocol_ref:'target'});p.bus.flush();assert.equal(p.A.observe(p.id).close_reason,'completed');
});
test('R07 invalid SessionClose leaves the session usable',()=>{
 const p=pair();assert.throws(()=>p.A.close(p.id,'invalid' as any));assert.equal(p.A.observe(p.id).state,'PROBING');assert.equal(messages(p.bus,'SessionClose').length,0);
});
test('R08 limited retention is refused in both recording modes; supported modes work',()=>{
 for(const record of [true,false]){
  const p=pair({},positive,{},record);
  for(const retention of ['session_only','until_handoff'] as const)assert.throws(()=>p.A.requestDisclosure(p.id,'x','audit',{retention}),/copies|copy/);
  assert.equal(p.A.session(p.id).pending.size,0);assert.equal(messages(p.bus,'DisclosureRequest').length,0);
  p.A.requestDisclosure(p.id,'x','audit');p.bus.flush();p.A.requestDisclosure(p.id,'x','audit',{retention:'unrestricted'});p.bus.flush();assert.equal(p.A.session(p.id).received.get('x')!.value,'yes');
 }
});
test('R09 evaluator deviations obey both known truth values and closed vocabulary',()=>{
 for(const truth of [true,false])for(const offered of [...RESULTS,'invalid'] as Result[]){
  const allowed:Result[]=truth?['compatible','conditionally_compatible','unknown','declined']:['incompatible','unknown','declined'];
  const p=pair({}, {conditions:{x:truth?'yes':'no'},policy:{x:'session'}},{evaluate:()=>({result:offered})});
  p.A.ask(p.id,[{key:'x',operator:'equals',value:'yes'}]);p.bus.flush();
  assert.equal(messages(p.bus,'CompatibilityResponse')[0].results[0].result,allowed.includes(offered)?offered:'declined');
  if(!allowed.includes(offered)){assert.equal(messages(p.bus,'Opportunity').length,0);assert(p.bus.events.some(e=>e.event==='evaluator_rejected'));}
 }
});
test('R09 unknown domain predicate still supports a trusted requires_disclosure evaluator',()=>{
 const p=pair({}, {},{evaluate:()=>({result:'requires_disclosure',requires:['evidence']})});
 p.A.ask(p.id,[{key:'domain_predicate',operator:'compatible_with',value:'class'}]);p.bus.flush();
 const reply=messages(p.bus,'CompatibilityResponse')[0];assert.equal(reply.results[0].result,'requires_disclosure');assert.deepEqual(reply.next.requires,['evidence']);assert.equal(messages(p.bus,'Opportunity').length,0);
});
class InspectableIndex extends MemoryIndex {
 queries:Projection[]=[];published:Projection[]=[];
 override query(p:Projection,now:number){this.queries.push(clone(p));return super.query(p,now);}
 override publish(ref:string,p:Projection){this.published.push(clone(p));super.publish(ref,p);}
}
test('R10 forbidden query content never crosses the index boundary',()=>{
 const bus=new MemoryLink(),index=new InspectableIndex(),provider=new MemoryProvider('p',()=>bus.now(),false,index);
 for(const surface of ['evaluation_only','never','session','network','discovery/consent'] as const){
  const A=bus.add('A',{authority,conditions:{categories:['QUERY_SECRET']},policy:{categories:surface}});
  assert.throws(()=>provider.query(A,{categories:['QUERY_SECRET']}));assert.throws(()=>provider.publish(A,{categories:['QUERY_SECRET']},'2026-10-03T12:00:00Z'));
 }
 assert.equal(index.queries.length,0);assert.equal(index.published.length,0);
});
test('R10 index receives reduced copies, queries have an independent TTL, revocation withdraws',()=>{
 const bus=new MemoryLink(),index=new InspectableIndex(),provider=new MemoryProvider('p',()=>bus.now(),false,index);
 const A=bus.add('A',{authority,conditions:{hidden:'SI_PRIVATE'},policy:{categories:'discovery'}});
 const attrs={categories:['co_investment']},ref=provider.publish(A,attrs,'2026-10-03T12:00:00Z');attrs.categories.push('modified');
 assert.equal(provider.query(A,{categories:['modified']}).length,0);assert.equal(provider.query(A,{categories:['co_investment']}).length,1);
 assert.equal(index.queries.at(-1)!.expires_at,new Date(bus.now()+300000).toISOString());
 assert.equal(JSON.stringify({queries:index.queries,published:index.published}).includes('SI_PRIVATE'),false);
 assert.equal(provider.resolve(ref),'A');assert.notEqual(index.resolve(ref,bus.now()),'A');
 A.changeState('REVOKED');assert.equal(provider.query(A,{categories:['co_investment']}).length,0);assert.throws(()=>index.resolve(ref,bus.now()));
});

let failed=0;for(const t of tests){try{t.fn();console.log('PASS',t.name);}catch(e){failed++;console.error('FAIL',t.name,e);}}
console.log(JSON.stringify({tests:tests.length,passed:tests.length-failed,failed,blind:false}));if(failed)process.exitCode=1;
