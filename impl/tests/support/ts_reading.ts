// Reads JSON cases on stdin and answers each with the TypeScript engine, for
// a Python test that checks both implementations against one oracle.
// {kind:'private', interest, key, value} -> boolean (privateFragment)
// {kind:'equals', held, value, hierarchy} -> result (truthful)
// {kind:'identity', key} -> boolean (identity under the core)
import {readFileSync} from 'node:fs';
import {identity,privateFragment,truthful} from '../../../impl-ts/src/evaluate.ts';
import {CORE,makeInterest} from '../../../impl-ts/src/types.ts';
const cases=JSON.parse(readFileSync(0,'utf8'));
const out=cases.map((c:any)=>{
 if(c.kind==='private')return privateFragment(makeInterest('i',c.interest),c.key,c.value);
 if(c.kind==='equals')return truthful({claim_id:'c',key:'k',operator:'equals',value:c.value},c.held,CORE,c.hierarchy);
 return identity(CORE,c.key);
});
process.stdout.write(JSON.stringify(out));
