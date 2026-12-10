import test from "node:test";
import assert from "node:assert/strict";
import {acceptStream,visibleStreamText,PREVIEW_MARKER,finalSeed,nextVisibleText,interruptedStreamMessage} from "./moacStream.mjs";
import {describeActivity} from "./cognitiveActivity.mjs";

const ev=(sequence,extra={})=>({message_id:"m",task_id:"a",sequence,channel:"CONTENT",text:"x",source:"HTTPInferenceBackend",state:"STREAMING",...extra});
const apply=(prev,detail)=>acceptStream(prev,detail,10);
const terminal=(sequence,state,extra={})=>ev(sequence,{channel:"OPERATIONAL",text:"",state,...extra});

test("real channel shape: duplicates ignored and contiguous content accumulated",()=>{
 const a=apply(null,ev(0,{channel:"THINKING",text:"r"}));
 const b=apply(a,ev(1,{text:"olá"}));
 assert.equal(b.thinking,"r");assert.equal(b.content,"olá");
 assert.equal(apply(b,ev(1,{text:"duplicado"})),b);
 const c=apply(b,terminal(2,"COMPLETED"));
 assert.equal(c.state,"COMPLETED");assert.equal(c.content,"olá");
 assert.equal(apply(c,ev(3,{text:"tardio"})),c);
});

test("late error after completion is authoritative for the stream, never reopens text",()=>{
 const a=apply(apply(null,ev(0)),terminal(1,"COMPLETED"));
 for(const state of ["ERROR","CANCEL_REQUESTED"]){
  const b=apply(a,terminal(2,state));
  assert.equal(b.state,state);assert.equal(b.content,"x");
  assert.equal(apply(b,ev(3)),b);
  assert.equal(apply(b,terminal(3,"COMPLETED")),b);
 }
});

test("same message cannot mix source content; actual MOAC error exception is accepted",()=>{
 const a=apply(null,ev(0,{source:"MOACVehicle",text:PREVIEW_MARKER+"rascunho"}));
 assert.equal(apply(a,ev(1,{text:"outro produtor"})),a);
 const b=apply(a,terminal(1,"ERROR"));
 assert.equal(b.state,"ERROR");assert.equal(b.source,"MOACVehicle");
 assert.equal(visibleStreamText(b.content),"rascunho");
 assert.equal(apply(b,ev(2,{source:"MOACVehicle"})),b);
});

test("legitimate replacement starts another message at zero and old chunks cannot return",()=>{
 const a=apply(null,ev(0,{source:"MOACVehicle",text:PREVIEW_MARKER+"rascunho"}));
 const b=apply(a,terminal(1,"COMPLETED",{source:"MOACVehicle"}));
 const c=apply(b,ev(0,{message_id:"new",replace:true,text:"final"}));
 assert.equal(c.content,"final");assert.equal(c.source,"HTTPInferenceBackend");
 assert.equal(c.startedAt,10);assert.equal(c.gap,false);
 assert.equal(apply(c,ev(2,{source:"MOACVehicle"})),c);
 assert.equal(finalSeed("final correto","final"),"final");
 assert.equal(finalSeed("final correto","rascunho"),"final correto");
});

test("loss of sequence never fabricates missing text; terminal failure beats partial label",()=>{
 const a=apply(null,ev(0,{text:"prefixo"}));
 const b=apply(a,ev(2,{text:"não anexar"}));
 assert.equal(b.gap,true);assert.equal(b.content,"prefixo");
 const run=stream=>describeActivity({pending:true,taskId:"a",stream});
 assert.equal(run(b).label,"Fluxo parcial");
 const c=apply(b,terminal(3,"ERROR"));
 assert.equal(c.gap,true);assert.equal(c.content,"prefixo");
 assert.equal(run(c).label,"Falha no fluxo");
 assert.equal(run(apply(b,terminal(3,"CANCEL_REQUESTED"))).label,"Interrupção solicitada");
});

test("presentation pacing does not split a surrogate pair or change final text",()=>{
 const target="a".repeat(23)+"😀"+"b".repeat(40);
 const next=nextVisibleText("",target);
 assert.equal(next,"a".repeat(23)+"😀");
 assert.equal(nextVisibleText("wrong",target,true),target);
});

test("stop saves only accepted response content, never the thinking channel",()=>{
 const thought=apply(null,ev(0,{channel:"THINKING",text:"private scratch"}));
 assert.equal(interruptedStreamMessage(thought,"a"),null);
 const content=apply(thought,ev(1,{text:"Resposta parcial"}));
 const cancelled=apply(content,terminal(2,"CANCEL_REQUESTED"));
 const message=interruptedStreamMessage(cancelled,"a");
 assert.equal(message.taskId,"a");
 assert.equal(message.resultStatus,"CANCELLED");
 assert.ok(message.text.startsWith("Resposta parcial"));
 assert.ok(!message.text.includes("private scratch"));
 assert.equal(interruptedStreamMessage(cancelled,null),null);
});

test("stop preserves procedural preview as unverified and never fabricates missing chunks",()=>{
 const a=apply(null,ev(0,{source:"MOACVehicle",text:PREVIEW_MARKER+"rascunho"}));
 const b=apply(a,ev(2,{source:"MOACVehicle",text:"missing gap"}));
 const message=interruptedStreamMessage(b,"a");
 assert.ok(message.text.includes("rascunho"));
 assert.ok(message.text.includes("não verificado"));
 assert.ok(!message.text.includes("missing gap"));
});

test("confirmed empty failed stream can show recovery without losing local deliberation",()=>{
 const a=apply(null,ev(0,{channel:"THINKING",text:"local draft",model:"qwen3:4b-thinking"}));
 const b=apply(a,terminal(1,"ERROR"));
 const c=apply(b,ev(0,{message_id:"retry",replace:true,text:"resposta"}));
 assert.equal(c.content,"resposta");
 assert.deepEqual(c.priorThinking,{model:"qwen3:4b-thinking",text:"local draft"});
 assert.equal(c.thinking,"");
 assert.equal(apply(c,ev(2)),c);
 const stopped=apply(a,terminal(1,"CANCEL_REQUESTED"));
 assert.equal(apply(stopped,ev(0,{message_id:"retry",replace:true})),stopped);
});

test("native deliberation and recovery identify actual cognitive phases",()=>{
 const stream=apply(null,ev(0,{channel:"THINKING",text:"local draft",model:"qwen3:4b-thinking"}));
 const event={task_id:"a",timestamp:1,kind:"native_deliberation",state:"INFERENCE_RUNNING",model:"qwen3:4b-thinking"};
 assert.equal(describeActivity({pending:true,taskId:"a",events:[event],stream}).label,"Deliberação neural recebida");
 const recovery={task_id:"a",timestamp:2,kind:"reasoning_recovery",state:"PROCESSING",summary:"Nova tentativa delimitada."};
 assert.equal(describeActivity({pending:true,taskId:"a",events:[event,recovery]}).label,"Recuperando resposta");
});
