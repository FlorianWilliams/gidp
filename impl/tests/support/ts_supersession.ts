// Runs sequences of questions and supersessions through the TypeScript
// engine's budget ledger, for a Python test that checks both
// implementations against one oracle. Reads JSON on stdin: {space, bits,
// dir, cases: [[{held} | {band}]]}; writes, per case, the results given
// (or "error" when the ledger raised).
import {readFileSync,mkdtempSync} from 'node:fs';
import {join} from 'node:path';
import {BudgetStore} from '../../../impl-ts/src/budget.ts';
const input=JSON.parse(readFileSync(0,'utf8'));
const truth=(h:number,b:{min:number;max:number})=>b.min<=h&&h<=b.max?'compatible':'incompatible';
const out=input.cases.map((steps:any[])=>{
 const store=new BudgetStore(join(mkdtempSync(join(input.dir,'l-')),'ledger.json'));
 let held:number=steps[0].held;const results:string[]=[];
 try{
  for(const s of steps.slice(1)){
   if('held' in s){held=s.held;continue;}
   const d=store.decide('local:si','n',input.space,input.bits,h=>truth(h as number,s.band) as any,()=>truth(held,s.band) as any,held);
   results.push(d.result);
  }
 }catch{results.push('error');}
 return results;
});
process.stdout.write(JSON.stringify(out));
