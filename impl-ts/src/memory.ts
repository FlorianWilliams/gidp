import {Agent} from './agent.ts';
import type {AgentOptions,Connection} from './agent.ts';
import {clone,makeInterest} from './types.ts';
import type {Fixture,Wire} from './types.ts';
export type Event={index:number;time:string;kind:'wire'|'local';from:string;to?:string;message?:Wire;event?:string;detail?:unknown};
interface Delivery {from:string;to:string;message:Wire;hold?:boolean;blocked?:boolean}
export class MemoryLink implements Connection {
 agents=new Map<string,Agent>();events:Event[]=[];queue:Delivery[]=[];retainsValues:boolean;
 private time=Date.parse('2026-10-02T12:00:00Z');
 private nextDelivery?:{from:string;type:string;hold?:boolean;blocked?:boolean};
 constructor(retainsValues=true){this.retainsValues=retainsValues;}
 now(){return this.time;}
 add(id:string,fixture:Fixture={},options:AgentOptions={},laboratory=false){
  const agent=new Agent(id,makeInterest(`si:${id}`,fixture,laboratory),this,options);this.agents.set(id,agent);return agent;
 }
 configureNext(from:string,type:string,opts:{hold?:boolean;blocked?:boolean}){this.nextDelivery={from,type,...opts};}
 send(from:string,to:string,message:Wire){
  const recorded=clone(message);
  if(!this.retainsValues&&recorded.type==='DisclosureResponse'&&recorded.status==='granted')delete recorded.value;
  this.events.push({index:this.events.length+1,time:new Date(this.time).toISOString(),kind:'wire',from,to,message:recorded});
  const control=this.nextDelivery?.from===from&&this.nextDelivery.type===message.type?this.nextDelivery:undefined;if(control)this.nextDelivery=undefined;
  this.queue.push({from,to,message:clone(message),hold:control?.hold,blocked:control?.blocked});
 }
 note(agent:string,event:string,detail:unknown){this.events.push({index:this.events.length+1,time:new Date(this.time).toISOString(),kind:'local',from:agent,event,detail:clone(detail)});}
 flush(){let delivered=0;while(true){const index=this.queue.findIndex(x=>!x.blocked);if(index<0)break;if(++delivered>10000)throw Error('Delivery loop');const item=this.queue.splice(index,1)[0];const target=this.agents.get(item.to);if(!target)throw Error('Unknown in-memory endpoint');target.receive(item.from,item.message,{hold:item.hold});}}
 deliver(request_id:string){const item=this.queue.find(x=>'request_id'in x.message&&x.message.request_id===request_id);if(!item)throw Error('No queued request');item.blocked=false;this.flush();}
 advance(ms:number){this.time+=ms;for(const agent of this.agents.values())agent.tick();this.flush();}
 inject(from:string,to:string,message:unknown){this.agents.get(to)!.receive(from,message);this.flush();}
}
