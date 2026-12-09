import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {MemoryLink} from '../src/memory.ts';
import {BudgetStore} from '../src/budget.ts';
import type {Profile,Fixture,JSONValue} from '../src/types.ts';
const profile=JSON.parse(readFileSync(new URL('../../profiles/co-investment-0.1.profile.json',import.meta.url),'utf8')) as Profile;
const ledger=join(mkdtempSync(join(tmpdir(),'gidp-demo-')),'ledger.json');
// Public, finite deployment hypothesis model. Chosen before the secret values,
// supplied explicitly: NOT inferred from them and NOT a GIDP profile default.
const domains:Record<string,JSONValue[]>={ticket_eur:[
 {min:10000,max:100000},{min:100000,max:500000},{min:200000,max:800000},{min:1000000,max:2000000}
],lead_commitment_eur:[250000,500000,1000000,2000000]};
const fixture=(ticket:JSONValue):Fixture=>({
 conditions:{sector:['ai_infrastructure'],geography:['europe'],ticket_eur:ticket,lead_commitment_eur:1000000,stage:'seed',principal_identity:'Private Principal'},
 policy:{sector:'discovery',geography:'discovery',stage:'discovery',ticket_eur:'evaluation_only',lead_commitment_eur:'evaluation_only',principal_identity:'session/principal_approval'},
 authority:{PROBE:true,DISCLOSE:true,INTRODUCE:true,COMMIT:false},conditional_on:['institutional_lead_attested'],conditional_on_policy:'evaluation_only',
 hierarchies:{geography:{france:'europe',dach:'europe',benelux:'europe',nordics:'europe',southern_europe:'europe'}}
});
const bus=new MemoryLink();
const options={profile,budget:new BudgetStore(ledger),budgetDomains:domains,coarsenEvaluationOnly:false};
// E-20: the lead's shape depends on the side; A is the follower, B the round.
const A=bus.add('A',fixture({min:100000,max:500000}),{...options,profileRole:'follower'}),B=bus.add('B',fixture({min:200000,max:800000}),{...options,profileRole:'round'});
const id=A.open('B',{purpose:'co_investment'});bus.flush();
const questions=()=>[
 {key:'sector',operator:'intersects',value:['ai_infrastructure']},
 {key:'geography',operator:'intersects',value:['france']},
 {key:'stage',operator:'equals',value:'seed'},
 {key:'ticket_eur',operator:'compatible_with',value:300000},
 {key:'lead_commitment_eur',operator:'overlaps',value:{min:500000,max:2000000}}
];
A.ask(id,questions());bus.flush();assert.equal(A.observe(id).session_status,'open');
B.ask(id,questions());bus.flush();
// A's latest response from B predates the reciprocal predicate: §14.6 has no
// status-refresh object, so ask a real additional (non-private) proposition.
A.ask(id,[{key:'stage',operator:'equals',value:'seed'}]);bus.flush();
assert.equal(A.observe(id).state,'QUALIFIED');
const opportunity=A.opportunity(id);assert.equal(opportunity.evaluated_dimensions,5);assert.deepEqual(opportunity.contingent_on,['undisclosed']);
A.requestConsent(id,'reveal_identity',['principal_identity']);bus.flush();B.principalAnswers(id,true);bus.flush();
A.requestDisclosure(id,'principal_identity','identity for direct introduction');bus.flush();
A.requestConsent(id,'handoff',['memory:negotiation']);bus.flush();A.handoff(id,{kind:'protocol',protocol_ref:'memory:negotiation'});bus.flush();
assert.equal(A.observe(id).close_reason,'completed');assert.equal(B.observe(id).close_reason,'completed');
for(const e of bus.events)if(e.message?.type==='DisclosureResponse'&&e.message.status==='granted')assert.equal(e.message.attribute,'principal_identity');
const result={description:'Synthetic co-investment run; no proof of a real institutional lead',profile:profile.profile,public_hypothesis_model:domains,opportunity,states:{A:A.observe(id),B:B.observe(id)},events:bus.events};
if(process.argv[2])writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({demo:'co-investment',passed:true,messages:bus.events.filter(e=>e.kind==='wire').length,opportunity,final_state:A.observe(id).state}));
