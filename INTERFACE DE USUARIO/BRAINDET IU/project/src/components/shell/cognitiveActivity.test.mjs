import test from "node:test";
import assert from "node:assert/strict";
import {describeActivity} from "./cognitiveActivity.mjs";
function fixtures(){
 const event=(kind,state,timestamp=1,task_id="a",extra={})=>({kind,state,timestamp,task_id,...extra});
 const run=(events=[],over={})=>describeActivity({pending:true,taskId:"a",events,...over});
 const start=event("task_started","PROCESSING");
 const neural=event("model_selected","INFERENCE_RUNNING",2);
 const stream=(source,extra={})=>({source,state:"STREAMING",content:"trecho",gap:false,...extra});
 const task=(phase,extra={})=>({phase,budget:{task_id:"a"},...extra});
 return [
 ["idle",run([],{pending:false}).id,"idle"],["no evidence",run().id,"waiting"],["other task",run([event("model_selected","INFERENCE_RUNNING",1,"b")]).id,"waiting"],
 ["start",run([start]).id,"working"],["inference",run([neural]).id,"inference"],["model detail",run([event("model_selected","INFERENCE_RUNNING",1,"a",{model:"qwen"})]).detail,"Modelo: qwen"],
 ["inference complete",run([event("inference_completed","INFERENCE_FINISHED")]).id,"returning"],["failure",run([event("inference_error","INFERENCE_FAILED")]).id,"blocked"],["unknown phase",run([event("unknown","PROCESSING")]).id,"waiting"],
 ["incomplete",run([event("task_finished","INCOMPLETE")]).id,"blocked"],["approval",run([event("task_finished","WAITING_AUTHORIZATION")]).label,"Aguardando autorização"],["pending",run([event("task_finished","PENDING")]).id,"waiting"],
 ["finished",run([event("task_finished","FINISHED")]).id,"returning"],["cancel event",run([event("task_finished","CANCEL_REQUESTED")]).label,"Interrupção solicitada"],["stop priority",run([neural],{stopping:true}).label,"Interrupção solicitada"],
 ["out of order",run([event("task_finished","FINISHED",3),neural]).id,"returning"],["stream alone cannot imply thought",run([],{stream:{thinking:"abc"}}).id,"waiting"],["missing task ID",run([neural],{taskId:null}).id,"waiting"],
 ["memory expression",run([start],{stream:stream("MOACMemory")}).id,"memory"],["procedural preview",run([neural],{stream:stream("MOACVehicle")}).id,"procedural"],["neural expression",run([neural],{stream:stream("HTTPInferenceBackend")}).id,"expression"],
 ["memory plus newer inference ambiguous",run([start,neural],{stream:stream("MOACMemory")}).id,"inference"],["unknown source",run([start],{stream:stream("external")}).id,"working"],
 ["empty content",run([neural],{stream:stream("HTTPInferenceBackend",{content:" "})}).id,"inference"],["partial sequence",run([neural],{stream:stream("MOACVehicle",{gap:true})}).label,"Fluxo parcial"],
 ["completed stream not task success",run([start],{stream:stream("MOACMemory",{state:"COMPLETED"})}).id,"working"],["stream error",run([start],{stream:stream("MOACMemory",{state:"ERROR"})}).id,"blocked"],
 ["stream cancel",run([start],{stream:stream("MOACMemory",{state:"CANCEL_REQUESTED"})}).label,"Interrupção solicitada"],["terminal overrides streaming",run([event("task_finished","FINISHED",3)],{stream:stream("MOACMemory")}).id,"returning"],
 ["task error overrides previous inference",run([neural],{task:task("ERROR")}).id,"blocked"],["task error other task ignored",run([neural],{task:task("ERROR",{budget:{task_id:"b"}})}).id,"inference"],
 ["task finish without reasoning",run([start],{task:task("FINISHED")}).id,"returning"],["budget exhausted",run([start],{task:task("FINISHED",{result_status:"BUDGET_EXHAUSTED"})}).label,"Limite atingido"],
 ["no ID no stream claim",run([],{taskId:null,stream:stream("MOACMemory")}).id,"waiting"],["cancel task overrides stream",run([neural],{task:task("CANCEL_REQUESTED"),stream:stream("HTTPInferenceBackend")}).label,"Interrupção solicitada"],
 ["pending stream after inference complete",run([event("inference_completed","INFERENCE_FINISHED")],{stream:stream("HTTPInferenceBackend")}).id,"returning"]
 ];
}
for(const [name,actual,expected] of fixtures())test(name,()=>assert.equal(actual,expected));

test("terminal result classification uses actual Kernel phase and result separately",()=>{
 const cases=[
  ["CANCELLED","Tarefa interrompida"],["CANCELLED_OR_EXPIRED","Tarefa interrompida"],
  ["ACTION_FAILED","Resultado bloqueado ou falho"],["ACTION_BLOCKED","Resultado bloqueado ou falho"],
  ["FAILED","Resultado bloqueado ou falho"],["UNAVAILABLE","Resultado bloqueado ou falho"],
  ["CAPABILITY_REQUIRED","Resultado bloqueado ou falho"],["CONTEXT_CHANGED","Resultado bloqueado ou falho"],
  ["TARGET_CHANGED","Resultado bloqueado ou falho"],["MODEL_ROLE_MISMATCH","Resultado bloqueado ou falho"],
  ["GOAL_UNVERIFIED","Resultado não confirmado"],["EFFECT_UNVERIFIED","Resultado não confirmado"],
  ["OBSERVATION_UNVERIFIED","Resultado não confirmado"],["PARTIAL_EFFECT_VERIFIED","Resultado não confirmado"],
  ["PARTIAL","Resultado não confirmado"],["PERCEPTION_INCOMPLETE","Resultado não confirmado"],
  ["VISUAL_INCOMPLETE","Resultado não confirmado"]
 ];
 for(const [result_status,label] of cases){
  const task={phase:"FINISHED",budget:{task_id:"a"},result_status};
  const event={kind:"task_finished",state:"FINISHED",task_id:"a",timestamp:2,result_status};
  for(const input of [{task},{events:[event]},{task,events:[event]}]){
   const actual=describeActivity({pending:true,taskId:"a",...input});
   assert.equal(actual.id,"blocked",result_status);
   assert.equal(actual.label,label,result_status);
  }
 }
});
test("finished observation does not imply goal verification; foreign failure ignored",()=>{
 const task={phase:"FINISHED",budget:{task_id:"a"},result_status:"OBSERVED"};
 const event={kind:"task_finished",state:"FINISHED",task_id:"other",timestamp:2,result_status:"FAILED"};
 const actual=describeActivity({pending:true,taskId:"a",task,events:[event]});
 assert.equal(actual.id,"returning");
 assert.match(actual.detail,/não necessariamente verificado/);
});

import {taskEventTarget} from "./cognitiveActivity.mjs";
test("Kernel task event ingress and actual GUI projection agree for every phase",()=>{
 const expected={PROCESSING:"waiting",FINISHED:"returning",ERROR:"blocked",PENDING:"waiting",CANCEL_REQUESTED:"waiting",WAITING_AUTHORIZATION:"waiting",INCOMPLETE:"blocked"};
 const start={phase:"PROCESSING",budget:{task_id:"a"}};
 assert.equal(taskEventTarget(null,start),"a");
 for(const [phase,id] of Object.entries(expected)){
  const task={phase,budget:{task_id:"a"},result_status:phase==="FINISHED"?"CONVERSATION":undefined};
  const accepted=taskEventTarget("a",task);
  assert.equal(accepted,"a",phase);
  assert.equal(describeActivity({pending:true,taskId:accepted,task}).id,id,phase);
  if(phase!=="PROCESSING")assert.equal(taskEventTarget("b",task),null,phase);
 }
 assert.equal(taskEventTarget("a",{phase:"UNKNOWN",budget:{task_id:"a"}}),null);
 assert.equal(taskEventTarget(null,{phase:"FINISHED",budget:{task_id:"a"}}),null);
 assert.equal(taskEventTarget(null,{phase:"PROCESSING",budget:{task_id:1}}),null);
});

import {reportedTokenCount} from "./cognitiveActivity.mjs";
test("telemetry preserves zero and distinguishes unknown counts",()=>{
 for(const n of [0,7,123])assert.equal(reportedTokenCount(n),n);
 for(const n of [null,undefined,false,true,-1,1.5,"7",NaN,Infinity,Number.MAX_SAFE_INTEGER+1])assert.equal(reportedTokenCount(n),undefined);
});

import {longResultFields} from "./cognitiveActivity.mjs";
test("long response retains the current terminal receipt and only its own trace",()=>{
 const trace={schema:"OC.1",task_id:"new",events:[{kind:"inference_completed",input_tokens:0,output_tokens:7}]};
 const result={reply:"texto final",long_task_id:"draft",task_budget:{task_id:"new"},status:"PARTIAL_ERROR",cognitive_trace:trace};
 const fields=longResultFields(result,42);
 assert.equal(fields.text,"texto final");
 assert.equal(fields.resultStatus,"PARTIAL_ERROR");
 assert.equal(fields.taskId,"new");assert.equal(fields.durationMs,42);
 assert.equal(fields.longDone,true);assert.equal(fields.longResumable,true);
 assert.equal(fields.cognitiveTrace,trace);
 for(const status of ["CANCELLED","COMPLETED","INCOMPLETE"]){
  const current=longResultFields({...result,status,cognitive_trace:{...trace,task_id:"old"}},NaN);
  assert.equal(current.resultStatus,status);
  assert.equal(current.longResumable,status==="CANCELLED");
  assert.equal(current.cognitiveTrace,undefined);assert.equal(current.durationMs,undefined);
 }
 assert.equal(longResultFields({...result,task_budget:undefined},0).cognitiveTrace,undefined);
});

import {correlatedResultTrace} from "./cognitiveActivity.mjs";
test("ordinary and long responses share the same exact trace identity boundary",()=>{
 const trace={schema:"OC.1",task_id:"a",events:[{kind:"inference_completed",output_tokens:0}]};
 const result={reply:"ok",long_task_id:"draft",task_budget:{task_id:"a"},cognitive_trace:trace};
 assert.equal(correlatedResultTrace(result),trace);
 assert.equal(longResultFields(result,0).cognitiveTrace,trace);
 for(const bad of [
  {...result,task_budget:undefined},
  {...result,task_budget:{task_id:""}},
  {...result,task_budget:{task_id:1}},
  {...result,cognitive_trace:{...trace,task_id:"b"}},
  {...result,cognitive_trace:{...trace,schema:"OC.2"}},
  {...result,cognitive_trace:null},
  null
 ]){
  assert.equal(correlatedResultTrace(bad),undefined);
  if(bad)assert.equal(longResultFields(bad,0).cognitiveTrace,undefined);
 }
});

import {neuralCostReceipt} from "./cognitiveActivity.mjs";
test("cost receipt distinguishes complete zero, partial, tool-only and invalid aggregates",()=>{
 const full={schema:"brainnet.neural_cost.v1",inference_operations:1,untracked_inference_reservations:0,tool_operations:2,input_reported_operations:1,output_reported_operations:1,input_subtotal:0,output_subtotal:0,unconfirmed_operations:0,complete:true,total_tokens:0};
 assert.deepEqual(neuralCostReceipt(full),full);
 const partial={...full,output_reported_operations:0,output_subtotal:null,unconfirmed_operations:1,complete:false,total_tokens:null};
 assert.deepEqual(neuralCostReceipt(partial),partial);
 const untracked={...full,untracked_inference_reservations:1,complete:false,total_tokens:null};
 assert.deepEqual(neuralCostReceipt(untracked),untracked);
 const toolOnly={...full,inference_operations:0,input_reported_operations:0,output_reported_operations:0,input_subtotal:null,output_subtotal:null,complete:false,total_tokens:null};
 assert.deepEqual(neuralCostReceipt(toolOnly),toolOnly);
 for(const value of [null,undefined,{...full,schema:"v2"},{...full,input_subtotal:false},{...full,output_subtotal:-1},{...full,total_tokens:1},{...full,complete:false},{...full,input_reported_operations:2},{...partial,total_tokens:0},{...toolOnly,total_tokens:0},{...full,unconfirmed_operations:1}])assert.equal(neuralCostReceipt(value),undefined);
 const trace={schema:"OC.1",task_id:"a",budget:{token_usage:{reported:0}}};
 const result={cognitive_trace:trace,task_budget:{task_id:"a",neural_cost:full},reply:"ok",long_task_id:"draft"};
 assert.deepEqual(correlatedResultTrace(result).budget.neural_cost,full);
 assert.deepEqual(longResultFields(result,0).cognitiveTrace.budget.neural_cost,full);
 assert.equal(correlatedResultTrace({...result,task_budget:{task_id:"b",neural_cost:full}}),undefined);
 assert.equal(correlatedResultTrace({...result,task_budget:{task_id:"a"},cognitive_trace:{...trace,budget:{neural_cost:full}}}).budget.neural_cost,undefined);
 assert.equal(trace.budget.neural_cost,undefined);
});

test("lite orb preserves breathing and reduced motion while removing rotating layers",async()=>{
 const {readFileSync}=await import("node:fs");
 const css=readFileSync(new URL("./cognitiveActivity.css",import.meta.url),"utf8");
 assert.match(css,/\.bn-cognitive-membrane\{[^}]*animation:bn-cognitive-breathe/);
 assert.doesNotMatch(css,/\[data-lite="1"\] \.bn-cognitive-orb \*[^{}]*\{[^}]*animation:none/);
 assert.match(css,/\[data-lite="1"\] \.bn-cognitive-current[^{}]*\{animation:none!important\}/);
 assert.match(css,/\[data-lite="1"\] \.bn-cognitive-membrane[^{}]*\{animation-duration:2.8s\}/);
 assert.match(css,/prefers-reduced-motion:reduce\)\{\.bn-cognitive-orb \*\{animation:none!important/);
 assert.match(css,/\[data-state="blocked"\] \.bn-cognitive-membrane\{animation:none\}/);
});

test("perception route shows chosen specialist only on actual dispatch",()=>{
 const event=(kind,state,timestamp=1,task_id="a",extra={})=>({kind,state,timestamp,task_id,...extra});
 const run=events=>describeActivity({pending:true,taskId:"a",events});
 const start=event("perception_route","PROCESSING",1,"a",{stage:"DESKFORGE_START",model:"DeskForge"});
 const dispatched=event("perception_route","INFERENCE_RUNNING",2,"a",{stage:"DESKFORGE_SCENE",model:"DeskForge-Q4_K_M.gguf",summary:"POST local"});
 const done=event("perception_route","INFERENCE_FINISHED",3,"a",{stage:"DESKFORGE_SCENE",model:"DeskForge-Q4_K_M.gguf"});
 assert.equal(run([start]).id,"working");
 assert.equal(run([start,dispatched]).id,"inference");
 assert.match(run([start,dispatched]).detail,/DeskForge-Q4_K_M\.gguf/);
 assert.equal(run([start,dispatched,done]).id,"returning");
});
