import assert from "node:assert/strict";
import {acceptStream,nextVisibleText,finalSeed,visibleStreamText,PREVIEW_MARKER} from "../src/components/shell/moacStream.mjs";

const ev=(id,seq,text,extra={})=>({message_id:id,sequence:seq,channel:"CONTENT",text,source:"MOACVehicle",state:"STREAMING",...extra});
let x=acceptStream(undefined,ev("preview",0,"a"),10);
assert.equal(x.content,"a");
assert.equal(acceptStream(x,ev("preview",0,"duplicate")),x);
x=acceptStream(x,ev("preview",1,"b"));
assert.equal(x.content,"ab");
assert.equal(acceptStream(x,ev("unknown",0,"late")),x);
x=acceptStream(x,ev("direct",0,"new",{source:"HTTPInferenceBackend",replace:true}));
assert.equal(x.content,"new");
assert.equal(x.startedAt,10);
assert.equal(acceptStream(x,ev("preview",2,"stale")),x);
x=acceptStream(x,ev("direct",2,"gap",{source:"HTTPInferenceBackend"}));
assert.equal(x.gap,true);
assert.equal(x.content,"new");
const text="A".repeat(500)+"😀"+"B".repeat(100);
let shown="",steps=0;
while(shown!==text&&steps<50){
  const next=nextVisibleText(shown,text);
  assert(text.startsWith(next)&&next.length>shown.length);
  assert(!/[\uD800-\uDBFF]$/.test(next));
  shown=next;steps++;
}
assert.equal(shown,text);
assert(steps>1&&steps<20);
assert.equal(nextVisibleText("",text,true),text);
assert.equal(finalSeed("abc","ab"),"ab");
assert.equal(finalSeed("abc","wrong"),"abc");
assert.equal(visibleStreamText(PREVIEW_MARKER+"hello"),"hello");
console.log("MOAC stream reducer and bounded pacing: OK");
