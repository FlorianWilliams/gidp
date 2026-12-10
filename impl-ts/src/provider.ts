import {Agent,Refusal} from './agent.ts';
import {clone,canonical} from './types.ts';
import type {Projection,JSONValue} from './types.ts';
import {identity,parseClass,policyOf} from './evaluate.ts';
import {validateWire} from './schema.ts';

const metadata=new Set(['type','version','expires_at','projection_id','endpoint','interest_ref']);
const attributesOf=(p:Projection)=>Object.fromEntries(Object.entries(p).filter(([k])=>!metadata.has(k))) as Record<string,JSONValue>;

// Simulated remote boundary: no Agent, Interest, policy, callback or routing table.
export class MemoryIndex {
 private entries=new Map<string,Projection>();
 publish(ref:string,projection:Projection){this.entries.set(ref,clone(projection));}
 withdraw(ref:string){this.entries.delete(ref);}
 query(projection:Projection,now:number){
  const query=attributesOf(clone(projection));
  const matches=[];
  for(const [projection_ref,p]of this.entries){
   if(Date.parse(p.expires_at)<=now){this.entries.delete(projection_ref);continue;}
   if(Object.entries(query).every(([k,v])=>{const a=Array.isArray(v)?v:[v],b=Array.isArray(p[k])?p[k]:[p[k]];return a.some(x=>b.some((y:unknown)=>canonical(x)===canonical(y)));}))matches.push({projection_ref,endpoint:p.endpoint});
  }
  return clone(matches);
 }
 resolve(ref:string,now:number){const p=this.entries.get(ref);if(!p||Date.parse(p.expires_at)<=now)throw new Refusal('§12.2','Unavailable candidate');return p.endpoint;}
}

// Trusted local adapter: authorization and content checks precede the boundary.
export class MemoryProvider {
 readonly withdrawalLatencyMs=0;
 readonly resolvesHierarchies:string[]=[];
 private serial=0;
 private publishers=new Map<string,{agent:Agent;projection:Projection}>();
 readonly id:string;readonly now:()=>number;readonly authorizedNetwork:boolean;readonly index:MemoryIndex;
 constructor(id:string,now:()=>number,authorizedNetwork=false,index=new MemoryIndex()){this.id=id;this.now=now;this.authorizedNetwork=authorizedNetwork;this.index=index;}
 private projection(agent:Agent,attributes:Record<string,JSONValue>,expires_at:string,projection_id:string,endpoint:string):Projection {
  const profile=agent.options.profile;
  if(Date.parse(expires_at)<=this.now())throw new Refusal('§11.1','Projection already expired');
  const projected:Record<string,JSONValue>={};
  for(const [key,value]of Object.entries(attributes)){
   const c=parseClass(policyOf(agent.interest,key,this.authorizedNetwork?['trusted_network_member']:[]));
   if(key==='principal_identity'||profile&&identity(profile,key)||!['public','discovery',...(this.authorizedNetwork?['network']:[])].includes(c.surface)||c.gate!=='none')throw new Refusal('§§11.2,24.11','Projection content not allowed');
   if(key==='relation'&&(!Array.isArray(value)||value.some(v=>v!=='complementary_counterparty')))throw new Refusal('§11.1','No direction-bearing relation');
   projected[key]=clone(value);
  }
  if(!Object.keys(projected).length)throw new Refusal('§11.1','At least one retrieval attribute');
  const p:Projection={type:'DiscoveryProjection',version:'gidp/0.2',expires_at,projection_id,endpoint,...projected};
  const validation=validateWire(p,profile);if(validation.length)throw new Refusal('§14 / schema',validation.join('; '));
  return p;
 }
 private authorizePublish(agent:Agent,approved:boolean){
  if(agent.interest.state!=='ACTIVE'||!agent.interest.confirmed||agent.interest.authority.PUBLISH_PROJECTION===false||(agent.interest.authority.PUBLISH_PROJECTION==='approval_required'&&!approved))throw new Refusal('§§9.4,11,16','Projection not authorized');
 }
 publish(agent:Agent,attributes:Record<string,JSONValue>,expires_at:string,approved=false):string {
  this.authorizePublish(agent,approved);
  const n=++this.serial,ref=this.id+':ref:'+n;
  const p=this.projection(agent,attributes,expires_at,this.id+':projection:'+n,this.id+':endpoint:'+n);
  this.index.publish(ref,clone(p));this.publishers.set(ref,{agent,projection:clone(p)});
  agent.projections.set(ref,{active:true,expires:Date.parse(expires_at)});agent.withdrawers.add(()=>this.withdraw(ref));return ref;
 }
 update(ref:string,p:Projection){
  const local=this.publishers.get(ref);if(!local)throw new Refusal('§12.2','Unknown projection_ref');
  this.index.resolve(ref,this.now());this.authorizePublish(local.agent,false);
  const next=this.projection(local.agent,attributesOf(p),p.expires_at,local.projection.projection_id,local.projection.endpoint);
  this.index.publish(ref,clone(next));local.projection=clone(next);local.agent.projections.set(ref,{active:true,expires:Date.parse(p.expires_at)});
 }
 withdraw(ref:string){
  this.index.withdraw(ref);const local=this.publishers.get(ref);
  if(local?.agent.projections.has(ref))local.agent.projections.get(ref)!.active=false;
  this.publishers.delete(ref);return{acknowledged:true,effective_at:new Date(this.now()).toISOString()};
 }
 query(agent:Agent,query:Record<string,JSONValue>,approved=false){
  if(agent.interest.authority.SEARCH===false||agent.interest.authority.SEARCH==='approval_required'&&!approved)throw new Refusal('§16','SEARCH not authorized');
  const n=++this.serial;
  const p=this.projection(agent,query,new Date(this.now()+300000).toISOString(),this.id+':query:'+n,this.id+':query-endpoint:'+n);
  return this.index.query(clone(p),this.now());
 }
 resolve(ref:string){const endpoint=this.index.resolve(ref,this.now());return this.publishers.get(ref)?.agent.id??endpoint;}
}
