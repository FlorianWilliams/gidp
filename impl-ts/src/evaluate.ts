import {canonical} from './types.ts';
import type {Claim,JSONValue,Interest,Profile,Result,Class,Surface,Gate} from './types.ts';
export const exposure:Record<Surface,number>={public:0,discovery:1,network:2,session:3,local:4};
export function parseClass(c:Class):{surface:Surface;gate:Gate;never:boolean}{
 if(c==='evaluation_only'||c==='never')return{surface:'local',gate:'none',never:c==='never'};
 const [surface,g='none']=c.split('/') as [Surface,Gate];
 if(!(surface in exposure)||!['none','consent','principal_approval'].includes(g)||surface==='local')throw Error('§10: invalid disclosure class');
 return{surface,gate:g,never:false};
}
export function policyOf(i:Interest,key:string,trust:string[]=[]):Class{
 const entry=i.policy[key];if(!entry)return'evaluation_only';if(typeof entry==='string')return entry;
 // Counterparty-dependent branches have no standard priority: require one match.
 const choices=Object.entries(entry).filter(([k])=>trust.includes(k)).map(([,v])=>v);
 return choices.length===1?choices[0]:'never';
}
export function valueOf(i:Interest,key:string):JSONValue|undefined{
 if(['conditional_on','provides','requires','excludes'].includes(key))return i[key as 'conditional_on'];
 return i.conditions[key];
}
// §10.6 (0.2): the core marks the three identity attributes its examples use; a profile may mark others.
export const identity=(p:Profile,k:string)=>['principal_identity','principal_name','organisation_name'].includes(k)||!!p.attributes[k]?.identifying;
// E-20: a value's shape comes from the manifest and the holder's role, never
// from the value. A floor accepts its value and more, a ceiling its value and
// less; the claim is answered against that set.
export function held(p:Profile|undefined,key:string,role:string|undefined,value:JSONValue|undefined):JSONValue|undefined{
 const attr=p?.attributes?.[key];if(!attr||attr.type==='range'||typeof value!=='number')return value;
 const raw=attr.shape??'point';const shape=typeof raw==='string'?raw:role!==undefined?raw[role]:undefined;
 if(shape===undefined)throw Error(`E-20: ${key} has a shape per role and this agent has no role`);
 return shape==='floor'?{min:value}:shape==='ceiling'?{max:value}:value;
}
export function interval(v:unknown):[number,number]|undefined {
 if(typeof v==='number'&&Number.isFinite(v))return[v,v];
 if(v&&typeof v==='object'&&!Array.isArray(v)){
  const o=v as any;if(!Object.keys(o).length||Object.keys(o).some(k=>k!=='min'&&k!=='max'))return;
  const lo=o.min??-Infinity,hi=o.max??Infinity;
  if(typeof lo==='number'&&typeof hi==='number'&&!Number.isNaN(lo)&&!Number.isNaN(hi)&&lo<=hi)return[lo,hi];
 }return;
}
const meets=(...bands:[number,number,boolean][])=>{
 if(bands.some(([l,h,c])=>l>h||(l===h&&!c)))return false;
 const lo=Math.max(...bands.map(b=>b[0])),hi=Math.min(...bands.map(b=>b[1]));
 if(lo!==hi)return lo<hi;
 return bands.every(([l,h,c])=>(l!==lo&&h!==lo)||c);
};
const ancestor=(a:string,b:string,h:Record<string,string>)=>{const seen=new Set<string>();while(h[a]&&!seen.has(a)){seen.add(a);a=h[a];if(a===b)return true;}return false;};
export function truthful(c:Claim,held:JSONValue|undefined,p:Profile,h:Record<string,string>={}):Result{
 const attr=p.attributes[c.key];
 if(held===undefined)return attr?.absent_means??'unknown';
 if(attr&&!attr.operators.includes(c.operator))return'unknown';
 // §14.2 (0.2): equals compares two scalars; over a set, a range or related places of the holder's hierarchy it has no defined answer.
 if(c.operator==='equals'){
  if(canonical(c.value)===canonical(held))return'compatible';
  if(typeof c.value==='object'||typeof held==='object')return'unknown';
  if(typeof c.value==='string'&&typeof held==='string'&&(ancestor(c.value,held,h)||ancestor(held,c.value,h)))return'unknown';
  return'incompatible';
 }
 if(c.operator==='intersects'){
  if(!Array.isArray(c.value)||c.value.some(x=>typeof x==='object')||(typeof held==='object'&&!Array.isArray(held)))return'unknown';
  const values=Array.isArray(held)?held:[held];let narrower=false;
  for(const v of c.value)for(const x of values){
   if(canonical(x)===canonical(v))return'compatible';
   if(typeof x==='string'&&typeof v==='string'){
    if(ancestor(x,v,h))return'compatible';
    if(ancestor(v,x,h)){if(attr?.general_value_means==='accepted_set')return'compatible';narrower=true;}
   }
  }return narrower?'unknown':'incompatible';
 }
 if(c.operator==='overlaps'){
  const a=interval(c.value);let b=interval(held);
  if(!a||!b||typeof c.value!=='object')return'unknown';
  // bounds_exclusive (profile format): a band's bounds do not belong to it; a held point, and the floor or ceiling its shape makes of it, keep the point.
  const overlap=attr?.bounds_exclusive?meets([a[0],a[1],false],[b[0],b[1],attr.type!=='range']):Math.max(a[0],b[0])<=Math.min(a[1],b[1]);
  return overlap?'compatible':'incompatible';
 }
 // A joint predicate's point form (profile format): is this one candidate value inside the holder's own value?
 if(p.qualification.joint_predicates?.some(j=>j.wire?.key===c.key&&j.wire?.operator===c.operator&&j.wire?.value==='point')){
  const b=interval(held);if(!b||typeof c.value!=='number'||!Number.isFinite(c.value))return'unknown';
  return(c.value>=b[0]&&c.value<=b[1])?'compatible':'incompatible';
 }
 return'unknown';
}
export function hierarchy(i:Interest,p:Profile,key:string):Record<string,string>{
 // Section 14.2: the hierarchy belongs to the Standing Interest; the profile supplies none.
 void p;return{...i.hierarchies[key]};
}
export function coarsen(r:Result,c:Class,allowed:readonly Result[]):Result{
 const desired=r==='compatible'&&c==='evaluation_only'?'conditionally_compatible':r;
 if(allowed.includes(desired))return desired;
 if(['compatible','conditionally_compatible','incompatible','unknown'].includes(desired)&&allowed.includes('unknown'))return'unknown';
 return'declined';
}
// Profile format (E-24): a point predicate that declares candidates is asked only at them; the budget was sized on those amounts alone.
export function candidate(c:Claim,p:Profile):boolean{
 const j=p.qualification.joint_predicates?.find(j=>j.wire?.key===c.key&&j.wire?.operator===c.operator);
 const listed=j?.wire?.candidates;
 return listed===undefined||(typeof c.value==='number'&&listed.includes(c.value));
}
// Profile format (P-05, E-18): cells are [k*w, (k+1)*w - 1] for a width, [edges[k], edges[k+1] - 1] for declared edges; a band is a union of whole cells and a point lies on an edge.
export function granularity(c:Claim,p:Profile):boolean{
 const spec=p.budget?.granularity?.[c.key] as {min_bucket_width?:number;edges?:number[]}|undefined;
 const g=spec?.min_bucket_width,edges=spec?.edges;if(!g&&!edges)return true;
 const edge=(n:number)=>Number.isInteger(n)&&(edges?edges.includes(n):n%(g as number)===0);
 if(c.operator==='compatible_with'&&typeof c.value==='number')return edge(c.value);
 if(c.operator!=='overlaps')return true;
 const r=interval(c.value);return !!r&&r[0]<=r[1]&&edge(r[0])&&edge(r[1]+1);
}
// §14.3 (0.2, after a review found the two implementations read "contains" differently): a claim on an attribute the requester holds as local or gated may not name a value the requester holds for it, as the whole value or as one of the exact values it pins: a scalar, an element of a list, a degenerate range.
const points=(v:JSONValue|undefined):string[]=>Array.isArray(v)?v.flatMap(points):v&&typeof v==='object'?((v as any).min!==undefined&&(v as any).min===(v as any).max?[canonical((v as any).min)]:[]):v===undefined?[]:[canonical(v)];
export function privateFragment(i:Interest,key:string,candidate:JSONValue,trust:string[]=[]):boolean{
 const held=valueOf(i,key);if(held===undefined||(Array.isArray(held)&&!held.length&&!(key in i.conditions)))return false;
 const c=parseClass(policyOf(i,key,trust));if(c.surface!=='local'&&c.gate==='none')return false;
 if(canonical(candidate)===canonical(held))return true;
 const mine=new Set(points(held));return points(candidate).some(p=>mine.has(p));
}
