import test from "node:test";
import assert from "node:assert/strict";
import {describeActivity} from "./cognitiveActivity.mjs";
function fixtures(){
 const event=(kind,state,timestamp=1,task_id="a",extra={})=>({kind,state,timestamp,task_id,...extra});
 const run=(events=[],over={})=>describeActivity({pending:true,taskId:"a",events,...over});
 return [
 ["idle",run([],{pending:false}).id,"idle"],["no evidence",run().id,"waiting"],["other task",run([event("model_selected","INFERENCE_RUNNING",1,"b")]).id,"waiting"],
 ["start",run([event("task_started","PROCESSING")]).id,"working"],["inference",run([event("model_selected","INFERENCE_RUNNING")]).id,"inference"],
 ["model detail",run([event("model_selected","INFERENCE_RUNNING",1,"a",{model:"qwen"})]).detail,"Modelo: qwen"],
 ["inference complete",run([event("inference_completed","INFERENCE_FINISHED")]).id,"returning"],["failure",run([event("inference_error","INFERENCE_FAILED")]).id,"blocked"],
 ["unknown phase",run([event("unknown","PROCESSING")]).id,"waiting"],["incomplete",run([event("task_finished","INCOMPLETE")]).id,"blocked"],
 ["approval",run([event("task_finished","WAITING_AUTHORIZATION")]).label,"Aguardando autorização"],["pending",run([event("task_finished","PENDING")]).id,"waiting"],
 ["finished",run([event("task_finished","FINISHED")]).id,"returning"],["cancel event",run([event("task_finished","CANCEL_REQUESTED")]).label,"Interrupção solicitada"],
 ["stop priority",run([event("model_selected","INFERENCE_RUNNING")],{stopping:true}).label,"Interrupção solicitada"],
 ["out of order",run([event("task_finished","FINISHED",3),event("model_selected","INFERENCE_RUNNING",2)]).id,"returning"],
 ["stream alone cannot imply thought",run([],{stream:{thinking:"abc"}}).id,"waiting"],["missing task ID",run([event("model_selected","INFERENCE_RUNNING")],{taskId:null}).id,"waiting"]];
}
for(const [name,actual,expected] of fixtures())test(name,()=>assert.equal(actual,expected));
