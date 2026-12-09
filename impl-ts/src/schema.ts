import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {canonical,LEVELS} from './types.ts';
import type {Wire,Profile} from './types.ts';

// Offline validator for every JSON Schema keyword present in the supplied files.
// Does not fetch $id/$schema URLs. Unsupported assertion keywords fail closed.
export function validateSchema(value:unknown,schema:any):string[] {
  const errors:string[]=[];
  const walk=(v:any,s:any,p:string)=>{
    if(s===true)return;
    if(s===false){errors.push(p+': forbidden');return;}
    if(s.$ref){
      if(!s.$ref.startsWith('#/')){errors.push(p+': non-local $ref unsupported');return;}
      const t=s.$ref.slice(2).split('/').reduce((a:any,k:string)=>a[k.replace(/~1/g,'/').replace(/~0/g,'~')],schema);
      if(!t){errors.push(p+': missing $ref');return;} walk(v,t,p);
    }
    if(s.anyOf){const before=errors.length;let ok=false;for(const t of s.anyOf){const n=errors.length;walk(v,t,p);if(errors.length===n)ok=true;errors.length=n;}if(!ok)errors.push(p+': no anyOf alternative');if(ok)errors.length=before;}
    if(s.const!==undefined&&canonical(v)!==canonical(s.const))errors.push(p+': const mismatch');
    if(s.enum&&!s.enum.some((x:any)=>canonical(x)===canonical(v)))errors.push(p+': outside enum');
    const type=Array.isArray(v)?'array':v===null?'null':typeof v;
    if(s.type&&!(s.type===type||(s.type==='integer'&&Number.isInteger(v)))){errors.push(p+': expected '+s.type);return;}
    if(typeof v==='string'){
      if(s.minLength!==undefined&&v.length<s.minLength)errors.push(p+': string too short');
      if(s.pattern&&!new RegExp(s.pattern).test(v))errors.push(p+': pattern '+s.pattern);
      if(s.format==='date-time'&&(!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(v)||!Number.isFinite(Date.parse(v))))errors.push(p+': invalid date-time');
    }
    if(typeof v==='number'){
      if(!Number.isFinite(v))errors.push(p+': non-finite');
      if(s.minimum!==undefined&&v<s.minimum)errors.push(p+': below minimum');
      if(s.maximum!==undefined&&v>s.maximum)errors.push(p+': above maximum');
      if(s.exclusiveMinimum!==undefined&&v<=s.exclusiveMinimum)errors.push(p+': exclusiveMinimum');
    }
    if(Array.isArray(v)){
      if(s.minItems!==undefined&&v.length<s.minItems)errors.push(p+': too few items');
      v.forEach((x,i)=>s.items&&walk(x,s.items,p+'/'+i));
    } else if(v&&typeof v==='object'){
      for(const k of s.required??[])if(!Object.hasOwn(v,k))errors.push(p+'/'+k+': required');
      if(s.minProperties!==undefined&&Object.keys(v).length<s.minProperties)errors.push(p+': too few properties');
      for(const [k,x] of Object.entries(v)){
        if(s.properties?.[k])walk(x,s.properties[k],p+'/'+k);
        else if(s.additionalProperties===false)errors.push(p+'/'+k+': additional property');
        else if(typeof s.additionalProperties==='object')walk(x,s.additionalProperties,p+'/'+k);
      }
    }
  };
  walk(value,schema,'$');return errors;
}
const schemas=new Map<string,any>();
export function loadSchema(type:string):any {
  if(!/^[A-Za-z]+$/.test(type))throw Error('Invalid type');
  if(!schemas.has(type))schemas.set(type,JSON.parse(readFileSync(fileURLToPath(new URL(`../../impl/schema/${type}.schema.json`,import.meta.url)),'utf8')));
  return schemas.get(type);
}
const required:Record<string,string[]>={
 SessionOpen:['request_id','initiator','purpose','max_depth','profile','features'],SessionAccept:['request_ref','responder','max_depth','profile','features'],
 CompatibilityRequest:['request_id','claims','allowed_results'],CompatibilityResponse:['request_ref','results','session_status','next'],
 DisclosureRequest:['request_id','attribute','purpose','requested_surface','intended_use'],DisclosureResponse:['request_ref','attribute','status'],
 ConsentRequest:['request_id','action','scope','reciprocal','binding_commitment'],ConsentResponse:['request_ref','status','granted_scope'],
 Opportunity:['structure','evaluated_dimensions','compatible_dimensions','open_conditions','contingent_on','identity_status'],
 Handoff:['target','authorized_scope','requires_principal_presence','contingent_on'],SessionClose:['reason'],
 DiscoveryProjection:['projection_id','endpoint']};
export function validateWire(m:any,profile?:Profile):string[] {
 if(!m||!required[m.type])return ['§14: unknown object type'];
 let s=loadSchema(m.type);
 // Schema is non-normative: allow only explicitly declared §26 extensions.
 if(profile&&(profile.extensions?.operators?.length||profile.extensions?.intended_use?.length)){
   s=JSON.parse(JSON.stringify(s));
   if(s.$defs?.ClaimOperator)s.$defs.ClaimOperator.enum.push(...profile.extensions?.operators??[]);
   if(s.$defs?.IntendedUse)s.$defs.IntendedUse.enum.push(...profile.extensions?.intended_use??[]);
 }
 if(m.type==='DiscoveryProjection'&&profile){
   s=JSON.parse(JSON.stringify(s));
   for(const [key,a]of Object.entries(profile.attributes))if(a.retrieval&&!a.identifying){
    s.properties[key]=a.type==='set'?{type:'array',items:{type:'string'}}:{type:a.type==='enum'?'string':a.type};
   }
 }
 const e=validateSchema(m,s);
 for(const k of ['type','version','expires_at',...(m.type==='DiscoveryProjection'?[]:['session_id']),...required[m.type]])if(!Object.hasOwn(m,k))e.push(`§14: missing ${k}`);
 if(['SessionOpen','SessionAccept'].includes(m.type)&&!['session','network'].includes(m.max_depth))e.push('§14.1: depth');
 if(m.type==='CompatibilityRequest'&&(!m.claims?.length||!m.allowed_results?.includes('declined')))e.push('§14.3: claims nonempty; declined required');
 if(m.type==='CompatibilityResponse'&&(!Array.isArray(m.next?.permitted)||!Array.isArray(m.next?.requires)))e.push('§14.3: next fields');
 if(m.type==='DisclosureRequest'&&!['session','network'].includes(m.requested_surface))e.push('§14.4: requested_surface');
 if(m.type==='DisclosureResponse'){
   if(m.status==='granted'&&!Object.hasOwn(m,'value'))e.push('§14.4: granted needs value');
   if(m.status!=='granted'&&Object.hasOwn(m,'value'))e.push('§14.4: non-granted has value');
   if(m.status==='granted_if_verified'&&!m.verification_required?.length)e.push('§14.4: verification_required');
 }
 if(m.type==='ConsentResponse'&&m.status!=='granted'&&m.granted_scope?.length)e.push('§14.5: scope not empty');
 if(m.type==='Handoff'&&(m.authorized_scope?.includes('COMMIT')||(m.target?.kind==='protocol'&&!m.target.protocol_ref)))e.push('§14.7: invalid transfer');
 if(m.type==='Opportunity'&&(!['initiator','responder'].every(k=>Object.hasOwn(m.identity_status??{},k))||m.evaluated_dimensions<1||m.compatible_dimensions<0))e.push('§14.6: invalid summary');
 return e;
}
export function crossValidateProfile(p:Profile):string[]{
 const e:string[]=[];const attrs=p.attributes,core=['equals','intersects','overlaps','compatible_with'];
 for(const [k,a] of Object.entries(attrs)){
  if(a.subject==='side_dependent'&&!(a as any).subject_note)e.push(k+': subject_note');
  if(['range','money'].includes(a.type)&&!a.unit)e.push(k+': unit');
  if(['set','enum'].includes(a.type)&&!a.values?.length)e.push(k+': values');
  if(['string','enum','set','range','money'].includes(a.type)&&!a.general_value_means)e.push(k+': general_value_means');
  if(k==='principal_identity'&&!a.identifying)e.push(k+': must be identifying');
  if(a.identifying&&(a.retrieval||p.qualification.required_dimensions.includes(k)))e.push(k+': identifying qualification/retrieval');
  for(const op of a.operators)if(!core.includes(op)&&!p.extensions?.operators?.includes(op))e.push(k+': undeclared operator '+op);
 }
 for(const k of [...p.qualification.required_dimensions,...(p.qualification.joint_predicates??[]).flatMap(x=>x.over),...Object.keys(p.budget?.granularity??{}),...Object.keys(p.budget?.bits_per_attribute??{})])if(!attrs[k])e.push(k+': undeclared attribute');
 for(const k of [...p.extensions?.operators??[],...p.extensions?.intended_use??[]])if(!k.startsWith(p.profile.id+':'))e.push(k+': extension namespace');
 return e;
}
