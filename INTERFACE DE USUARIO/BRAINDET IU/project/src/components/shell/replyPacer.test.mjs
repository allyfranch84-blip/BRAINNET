import test from "node:test";
import assert from "node:assert/strict";
import {createReplyPacer} from "./replyPacer.mjs";
import {nextVisibleText} from "./moacStream.mjs";
function fixture(){
 let id=0,count=0,canceled=0;const frames=new Map(),outputs=[];
 const requestFrame=fn=>{count++;frames.set(++id,fn);return id;};
 const cancelFrame=n=>{if(frames.delete(n))canceled++;};
 const pacer=createReplyPacer({requestFrame,cancelFrame,advance:nextVisibleText,onText:v=>outputs.push(v)});
 const drain=()=>{let ticks=0;while(frames.size){if(++ticks>1000)throw Error("infinite loop");const [k,fn]=frames.entries().next().value;frames.delete(k);fn();}return ticks;};
 return {pacer,frames,outputs,drain,count:()=>count,canceled:()=>canceled};
}
function tests(){
 const out=[];const check=(name,actual,expected)=>out.push([name,actual,expected]);
 let a=fixture();
 a.pacer.mode({visible:false,immediate:false});
 for(let i=1;i<=100;i++)a.pacer.update("a".repeat(i*24));
 check("hidden trace schedules no frames",a.count(),0);
 check("hidden trace emits no text",a.outputs.length,0);
 a.pacer.mode({visible:true,immediate:false});
 check("resume one pending frame",a.frames.size,1);
 a.drain();check("resume complete latest target",a.outputs.at(-1).length,2400);
 const visibleFrames=a.count();
 a=fixture();a.pacer.update("a".repeat(400));const queued=[...a.frames.values()][0];
 a.pacer.mode({visible:false,immediate:false});check("hide cancels pending frame",a.frames.size,0);
 queued();check("stale callback ignored",a.outputs.length,0);
 a.pacer.update("b".repeat(300));a.pacer.mode({visible:true,immediate:true});check("immediate resume latest",a.outputs.at(-1),"b".repeat(300));check("immediate no frame",a.frames.size,0);
 a=fixture();a.pacer.mode({visible:true,immediate:true});a.pacer.update("conteúdo");check("lite text immediate",a.outputs[0],"conteúdo");check("lite zero frames",a.count(),0);
 a.pacer.update("conteúdo");check("same text no extra emit",a.outputs.length,1);
 a=fixture();a.pacer.update("a".repeat(800));a.pacer.update("b".repeat(900));check("coalesced updates one frame",a.frames.size,1);a.drain();check("replacement preserved",a.outputs.at(-1),"b".repeat(900));
 a=fixture();a.pacer.update("a".repeat(23)+"😀"+"b".repeat(20));a.drain();check("no split surrogate",a.outputs.every(v=>!(/[\uD800-\uDBFF]$/.test(v))),true);
 a=fixture();a.pacer.update("a".repeat(200));const stale=[...a.frames.values()][0];a.pacer.dispose();stale();a.pacer.update("ignored");check("dispose cancels frame",a.frames.size,0);check("dispose no outputs",a.outputs.length,0);
 a=fixture();a.pacer.update("a".repeat(400));a.pacer.mode({visible:true,immediate:true});check("reduced-motion cancels queued",a.frames.size,0);check("reduced-motion flush",a.outputs.at(-1).length,400);
 return {out,visibleFrames};
}
for(const [name,actual,expected] of tests().out)test(name,()=>assert.equal(actual,expected));
