import {mkdirSync,openSync,closeSync,readFileSync,writeFileSync,renameSync,fsyncSync,unlinkSync,existsSync} from 'node:fs';
import {dirname} from 'node:path';
import {createHash} from 'node:crypto';
import {canonical,clone} from './types.ts';
import type {JSONValue,Result} from './types.ts';
interface Account {model:string;initial:number;remaining:JSONValue[];answers:number;spent?:number}
interface Ledger {version:1;accounts:Record<string,Account>}
// §24.3: a value the declared model cannot hold is a configuration error, raised to the operator and never answered.
export class ConfigurationError extends Error {constructor(message:string){super(message);this.name='ConfigurationError';}}
export class BudgetStore {
 path:string;
 constructor(path:string){this.path=path;mkdirSync(dirname(path),{recursive:true});}
 // Admission + posterior update commit atomically before a response is emitted.
 decide(interest:string,key:string,domain:JSONValue[]|undefined,bits:number,evaluate:(h:JSONValue)=>Result,actual:()=>Result,held?:JSONValue):{result:Result;reason?:string}{
  if(!domain?.length)return{result:'declined',reason:'D07: missing public hypothesis domain'};
  const possibilities=[...new Map(domain.map(v=>[canonical(v),v])).values()];
  const lock=this.path+'.lock';let fd:number;
  try{fd=openSync(lock,'wx',0o600);}catch{return{result:'declined',reason:'D08: ledger locked or unavailable'};}
  try{
   const data:Ledger=existsSync(this.path)?JSON.parse(readFileSync(this.path,'utf8')):{version:1,accounts:{}};
   if(data.version!==1)throw Error('Unsupported ledger');
   const model=createHash('sha256').update(canonical({possibilities,bits})).digest('hex');
   const id=canonical([interest,key]);
   const a=data.accounts[id]??{model,initial:possibilities.length,remaining:clone(possibilities),answers:0};
   if(a.model!==model)return{result:'declined',reason:'D08: changed model cannot reset ledger'};
   // A superseding version keeps the interest's id and this ledger (R-22). A held value no surviving hypothesis matches was not what the answers so far described: what they revealed stays spent, and the survivors restart from the whole space.
   let spent=a.spent??0,survivors=a.remaining;
   if(held!==undefined&&!survivors.some(h=>canonical(h)===canonical(held))){spent+=Math.log2(a.initial/survivors.length);survivors=clone(possibilities);}
   const partitions=new Map<Result,JSONValue[]>();
   for(const h of survivors){const r=evaluate(h);partitions.set(r,[...partitions.get(r)??[],h]);}
   if([...partitions.values()].some(xs=>spent+Math.log2(a.initial/xs.length)>bits+1e-12))return{result:'declined',reason:'§24.3: worst-case information budget'};
   const result=actual(),remaining=partitions.get(result);
   // Actual secret outside the public model is a configuration fault, never a reset.
   if(!remaining)throw new ConfigurationError(`§24.3: ${key}: the held value gives an answer no declared hypothesis gives`);
   data.accounts[id]={...a,remaining,spent,answers:a.answers+1};
   const temp=this.path+'.next';const f=openSync(temp,'w',0o600);
   try{writeFileSync(f,JSON.stringify(data));fsyncSync(f);}finally{closeSync(f);}
   renameSync(temp,this.path);const d=openSync(dirname(this.path),'r');try{fsyncSync(d);}finally{closeSync(d);}
   return{result};
  }catch(e){if(e instanceof ConfigurationError)throw e;return{result:'declined',reason:'D08: ledger failure; fail closed'};}
  finally{closeSync(fd);unlinkSync(lock);}
 }
}
