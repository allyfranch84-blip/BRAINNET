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
