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
