import test from "node:test";
import assert from "node:assert/strict";
import {validateMessageQueue,queueMayContinue} from "./messageQueue.mjs";
test("validação atômica e ordem",()=>{
 assert.deepEqual(validateMessageQueue([" a ","b"]).messages,["a","b"]);
 for(const invalid of [[],[""],["/fila"],Array(51).fill("a"),["x".repeat(12001)]])assert.equal(validateMessageQueue(invalid).ok,false);
});
test("confirmação e efeitos incertos bloqueiam dependências",()=>{
 for(const status of ["RUNNING","BROWSER_REQUESTED","BROWSER_CHOICE_REQUIRED","INPUT_SENT","INCOMPLETE","PARTIAL_EFFECT_VERIFIED","WAITING_AUTHORIZATION"])assert.equal(queueMayContinue({status},false),false);
 assert.equal(queueMayContinue({status:"CONVERSATION"}),true);
 assert.equal(queueMayContinue({status:"FAILED"},false),true);
 assert.equal(queueMayContinue({status:"FAILED",dispatched:true},false),false);
});

test("real SharedTaskBudget count prevents advancing despite a nominal success status",()=>{
 for(const status of ["CONVERSATION","EFFECT_VERIFIED","OBSERVED","FAILED"]){
  for(const inflight of [1,2,-1,0.5,"0",null,false,{},["op"]]){
   assert.equal(queueMayContinue({status,task_budget:{inflight}},false),false);
  }
 }
 assert.equal(queueMayContinue({status:"CONVERSATION",task_budget:{inflight:0}}),true);
 assert.equal(queueMayContinue({status:"CONVERSATION",task_budget:{inflight:[]}}),true);
 assert.equal(queueMayContinue({status:"CONVERSATION"}),true);
});
test("explicitly unverified dispatched goals never release the next item",()=>{
 for(const field of ["goal_verified","sucesso_real"]){
  assert.equal(queueMayContinue({status:"EFFECT_VERIFIED",dispatched:true,[field]:false},false),false);
  assert.equal(queueMayContinue({status:"OBSERVED",dispatched:false,[field]:false}),true);
 }
 assert.equal(queueMayContinue({status:"EFFECT_VERIFIED",dispatched:true,goal_verified:true,task_budget:{inflight:0}}),true);
});
