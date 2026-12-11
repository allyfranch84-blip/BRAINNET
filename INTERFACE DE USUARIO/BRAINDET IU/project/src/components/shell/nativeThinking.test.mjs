import test from "node:test";
import assert from "node:assert/strict";
import {acceptNativeThinking as accept} from "./nativeThinking.mjs";
const event=(id,sequence,text,state="STREAMING",task_id="task")=>({task_id,inference_id:id,sequence,text,state,model:"local",stage:"intent"});
test("native words survive separate inference stages without answer replacement",()=>{
 let s=accept({},event("one",0,"Olá "));
 s=accept(s,event("one",1,"mundo"));
 s=accept(s,event("one",2,"","COMPLETED"));
 s=accept(s,event("two",0,"Outra etapa"));
 assert.deepEqual(s.task.map(x=>x.text),["Olá mundo","Outra etapa"]);
 assert.equal(accept(s,event("one",3,"late")),s);
 assert.equal(accept(s,event("two",0,"duplicate")),s);
});
test("absence, gaps and task separation are explicit",()=>{
 let s=accept({},event("a",0,"","COMPLETED"));
 s=accept(s,event("b",2,"partial","STREAMING","other"));
 assert.equal(s.task[0].text,"");
 assert.equal(s.other[0].gap,true);
 assert.equal(s.task.length,1);
});
