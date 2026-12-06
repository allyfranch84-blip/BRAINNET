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

const receipt=(kind,state,extra={})=>({task_id:"a",timestamp:10,source:"BrainnetBridge._vehicle_chat",evidence_version:1,kind,state,...extra});
const project=(events,extra={})=>describeActivity({pending:true,taskId:"a",events,...extra});
test("actual plan boundary",()=>assert.equal(project([receipt("expression_plan_started","PLAN_STARTED")]).id,"planning"));
test("plan built not truth",()=>assert.match(project([receipt("expression_plan_built","PLAN_BUILT")]).detail,/não verificados/));
test("failed plan",()=>assert.equal(project([receipt("expression_plan_failed","PLAN_FAILED")]).id,"waiting"));
test("study not learning",()=>assert.equal(project([receipt("source_study_started","STUDY_STARTED")]).id,"study"));
test("stored proposals",()=>assert.equal(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:2,facts_verified:false})]).id,"learning_receipt"));
test("zero additions not learning",()=>assert.notEqual(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:0,facts_verified:false})]).id,"learning_receipt"));
test("unverified provenance",()=>assert.notEqual(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:2,facts_verified:false,source:"external"})]).id,"learning_receipt"));
test("wrong evidence version",()=>assert.notEqual(project([receipt("expression_plan_started","PLAN_STARTED",{evidence_version:2})]).id,"planning"));
test("other task ignored",()=>assert.notEqual(project([receipt("expression_plan_started","PLAN_STARTED",{task_id:"b"})]).id,"planning"));
test("terminal wins",()=>assert.equal(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:2,facts_verified:false})],{task:{budget:{task_id:"a"},phase:"FINISHED"}}).id,"returning"));
test("truth claim rejected",()=>assert.notEqual(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:2,facts_verified:true})]).id,"learning_receipt"));
test("cancel wins",()=>assert.equal(project([receipt("expression_plan_started","PLAN_STARTED")],{stopping:true}).id,"waiting"));

test("stream error overrides stored proposals",()=>assert.equal(project([receipt("study_proposals_stored","PROPOSALS_STORED",{units_added:2,facts_verified:false})],{stream:{state:"ERROR"}}).id,"blocked"));
test("stream cancellation overrides plan start",()=>assert.equal(project([receipt("expression_plan_started","PLAN_STARTED")],{stream:{state:"CANCEL_REQUESTED"}}).label,"Interrupção solicitada"));
