import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

const source=readFileSync(new URL("../MasterShell_(1).jsx",import.meta.url),"utf8");
const start=source.indexOf("function paintVision(");
const end=source.indexOf("// Infer a relation",start);
const paint=new Function(source.slice(start,end)+"\nreturn paintVision;")();
function fixture(){
 const calls=[];
 const context=new Proxy({measureText:s=>({width:s.length*6})},{get:(o,k)=>o[k]||((...a)=>calls.push([k,...a]))});
 const canvas={width:400,height:200,getContext:()=>context};
 const image={naturalWidth:400,naturalHeight:200};
 return {calls,canvas,image};
}
test("live preview draws actual DeskForge POST rectangle and no fabricated crosshair",()=>{
 const {calls,canvas,image}=fixture();
 paint(canvas,{shapes:[],deskforge_view:{state:"INFERENCE_RUNNING",box:[.25,.25,.75,.75]},focus:null},image,null,{focus:true,shapes:false});
 const rect=calls.find(c=>c[0]==="strokeRect");
 assert.ok(rect);
 assert.deepEqual(rect.slice(1),[102,52,196,96]);
 assert.ok(calls.some(c=>c[0]==="fillText"&&c[1].includes("DESKFORGE")));
 assert.ok(!calls.some(c=>c[0]==="arc"));
});
test("no region overlay without an active request or with invalid geometry",()=>{
 for(const gaze of [null,{state:"STOPPED",box:[0,0,1,1]},{state:"INFERENCE_RUNNING",box:[-.1,0,1,1]}]){
  const {calls,canvas,image}=fixture();
  paint(canvas,{shapes:[],deskforge_view:gaze,focus:null},image,null,{focus:true,shapes:false});
  assert.ok(!calls.some(c=>c[0]==="strokeRect"));
 }
});
