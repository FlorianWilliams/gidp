// Wire fields: GIDP §14. Local structures are a binding choice (D01/D05).
export type JSONValue = null | boolean | number | string | JSONValue[] | {[key:string]: JSONValue};
export const RESULTS = ['compatible','incompatible','conditionally_compatible','unknown','requires_disclosure','declined'] as const;
export type Result = typeof RESULTS[number];
export const LEVELS = ['OBSERVE','SEARCH','PUBLISH_PROJECTION','PROBE','DISCLOSE','INTRODUCE','NEGOTIATE_NONBINDING','COMMIT'] as const;
export type Level = typeof LEVELS[number];
export type Authority = boolean | 'approval_required';
export type Surface = 'public'|'discovery'|'network'|'session'|'local';
export type Gate = 'none'|'consent'|'principal_approval';
export type Class = 'evaluation_only'|'never'|Surface|`${Surface}/${Gate}`;
export type Role = 'A'|'B';
export const other = (r:Role):Role => r === 'A' ? 'B' : 'A';
export type State = 'REQUESTED'|'PROBING'|'DISCLOSURE_PENDING'|'QUALIFIED'|'CONSENT_PENDING'|'CONSENTED'|'HANDED_OFF'|'CLOSED';
export type Status = 'open'|'potentially_compatible'|'incompatible'|'closed';
export type CloseReason = 'declined'|'incompatible'|'unsupported'|'expired'|'completed'|'unspecified';
export type ConsentAction = 'disclose_attributes'|'reveal_identity'|'establish_direct_contact'|'handoff';
export type IdentityStatus = 'not_requested'|'pending_principal_approval'|'granted'|'declined';
export type DisclosureStatus = 'granted'|'declined'|'pending_principal_approval'|'granted_if_verified'|'granted_if_reciprocal';
export interface Claim {claim_id:string;key:string;operator:string;value:JSONValue;supersedes?:string[];desired?:boolean|null}
export interface Outcome {claim_id:string;key:string;result:Result}
export interface Base {type:string;version:'gidp/0.2';session_id:string;expires_at:string}
export interface Open extends Base {type:'SessionOpen';request_id:string;initiator:string;purpose:string;max_depth:'network'|'session';profile:string;features:string[];projection_ref?:string;trust_context?:Record<string,JSONValue>}
export interface Accept extends Base {type:'SessionAccept';request_ref:string;responder:string;max_depth:'network'|'session';profile:string;features:string[]}
export interface Ask extends Base {type:'CompatibilityRequest';request_id:string;claims:Claim[];allowed_results:Result[]}
export interface Answer extends Base {type:'CompatibilityResponse';request_ref:string;results:Outcome[];session_status:Status;next:{permitted:string[];requires:string[]};contingent_on?:string[]}
export interface Disclose extends Base {type:'DisclosureRequest';request_id:string;attribute:string;purpose:string;requested_surface:'network'|'session';intended_use:string;retention?:'session_only'|'until_handoff'|'unrestricted';reciprocal?:boolean}
export interface Disclosure extends Base {type:'DisclosureResponse';request_ref:string;attribute:string;status:DisclosureStatus;value?:JSONValue;verification_required?:string[]}
export interface Consent extends Base {type:'ConsentRequest';request_id:string;action:ConsentAction;scope:string[];reciprocal:boolean;binding_commitment:false}
export interface Decision extends Base {type:'ConsentResponse';request_ref:string;status:'granted'|'declined'|'pending_principal_approval';granted_scope:string[]}
export interface Opportunity extends Base {type:'Opportunity';structure:string;evaluated_dimensions:number;compatible_dimensions:number;open_conditions:string[];contingent_on:string[];identity_status:Record<'initiator'|'responder',IdentityStatus>;desired?:Partial<Record<'initiator'|'responder',DesiredTally>>}
export interface DesiredTally {asked:number;compatible:number;conditionally_compatible:number}
export interface Handoff extends Base {type:'Handoff';target:{kind:'human'|'workflow'|'protocol';protocol_ref?:string};authorized_scope:Level[];evidence?:Partial<Record<Level,string>>;requires_principal_presence:boolean;contingent_on:string[]}
export interface Close extends Base {type:'SessionClose';reason:CloseReason;request_ref?:string;ignored_scope?:Level[]}
export type Request = Open|Ask|Disclose|Consent;
export type Response = Accept|Answer|Disclosure|Decision;
export type Wire = Request|Response|Opportunity|Handoff|Close;
export interface Projection {type:'DiscoveryProjection';version:'gidp/0.2';expires_at:string;projection_id:string;endpoint:string;interest_ref?:string;categories?:string[];domains?:string[];geographies?:string[];relation?:string[];[key:string]:unknown}
export interface Attribute {
  subject:string; type:string; operators:string[]; absent_means?:'unknown'|'declined';
  general_value_means?:'approximate_knowledge'|'accepted_set'; bounds?:{min?:number;max?:number};
  identifying?:boolean; retrieval?:boolean; bounds_exclusive?:boolean; values?:string[]; unit?:string;
  shape?:'point'|'floor'|'ceiling'|Record<string,'point'|'floor'|'ceiling'>;
}
export interface Profile {
  manifest?:string; profile:{id:string;version:string;wire:string;title:string;description:string;roles?:string[]};
  attributes:Record<string,Attribute>;
  qualification:{required_dimensions:string[];joint_predicates?:{name:string;over:string[];semantics:string;computable_from:string;wire?:{key:string;operator:string;value:'point';satisfied_when:'both_directions'|'one_direction';candidates?:number[]}}[];opportunity_meaning:string};
  budget?:{granularity?:Record<string,{min_bucket_width?:number;edges?:number[]}>;bits_per_attribute?:Record<string,number>;scope?:string};
  extensions?:{operators?:string[];intended_use?:string[]};
}
export interface Interest {
  id:string;version:number;principal_ref:string;state:'DRAFT'|'ACTIVE'|'SUSPENDED'|'EXPIRED'|'REVOKED'|'SUPERSEDED';
  conditions:Record<string,JSONValue>;policy:Record<string,Class|Record<string,Class>>;
  authority:Record<Level,Authority>;conditional_on:string[];provides:JSONValue[];requires:JSONValue[];excludes:JSONValue[];
  required_dimensions:string[];pre_approved:string[];hierarchies:Record<string,Record<string,string>>;
  validity:{not_before:string;expires_at:string};confirmed:boolean;
}
export interface Fixture {
  conditions?:Record<string,JSONValue>; policy?:Interest['policy']; authority?:Partial<Record<Level,Authority>>;
  conditional_on?:string[];conditional_on_policy?:Class;provides?:JSONValue[];requires?:JSONValue[];excludes?:JSONValue[];
  required_dimensions?:string[];pre_approved?:string[];hierarchies?:Record<string,Record<string,string>>;
}
export const clone = <T>(x:T):T => JSON.parse(JSON.stringify(x));
export function canonical(x:unknown):string {
  if (Array.isArray(x)) return '['+x.map(canonical).join(',')+']';
  if (x && typeof x === 'object') return '{'+Object.entries(x).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';
  return JSON.stringify(x) ?? 'undefined';
}
export const unique = <T>(items:T[]):T[] => [...new Set(items)];
export function makeInterest(id:string,f:Fixture={},laboratory=false):Interest {
  const authority = Object.fromEntries(LEVELS.map(l=>[l,false])) as Record<Level,Authority>;
  if(laboratory) Object.assign(authority,{OBSERVE:true,SEARCH:true,PUBLISH_PROJECTION:true,PROBE:true,DISCLOSE:true,INTRODUCE:'approval_required'});
  Object.assign(authority,f.authority);
  if(authority.COMMIT!==false) throw Error('§16.1: COMMIT must be false');
  for(const v of Object.values(authority)) if(![true,false,'approval_required'].includes(v)) throw Error('§16.1: invalid authority');
  const policy = {principal_identity:'evaluation_only',...clone(f.policy ?? {})} as Interest['policy'];
  if(f.conditional_on_policy) policy.conditional_on=f.conditional_on_policy;
  return {id,version:1,principal_ref:`local:${id}`,state:'ACTIVE',conditions:clone(f.conditions??{}),policy,authority,
    conditional_on:clone(f.conditional_on??[]),provides:clone(f.provides??[]),requires:clone(f.requires??[]),excludes:clone(f.excludes??[]),
    required_dimensions:[...(f.required_dimensions??[])],pre_approved:[...(f.pre_approved??[])],hierarchies:clone(f.hierarchies??{}),
    validity:{not_before:'2026-01-01T00:00:00Z',expires_at:'2027-01-01T00:00:00Z'},confirmed:true};
}
export const CORE:Profile = {profile:{id:'core',version:'0.1',wire:'gidp/0.2',title:'Core',description:'Screening only'},attributes:{},qualification:{required_dimensions:[],opportunity_meaning:'Every standing proposition at qualification had a qualifying answer.'}};
