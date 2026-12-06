import test from "node:test";
import assert from "node:assert/strict";
import {makeSimulationState,savedSimulationParams,prepareSimulationSave} from "./simulationState.mjs";
function fixtures(){
 const v={version:1,type:"simulation",title:"Cenário de teste",model:"workflow",params:{tasks:100,reuse:80,tokens:1000}};
 const p={tasks:200,reuse:60,tokens:500},s=makeSimulationState(v,p),m={id:"one",role:"ai",text:"Original",visual:v},rows=[m,{id:"two",role:"user",text:"Pedido"}];
 const updated=prepareSimulationSave(rows,"one",p);
 return [
 ["valid state",s?.params.tasks,200],["preserve source",updated?.[0].visual.params.tasks,100],["preserve text",updated?.[0].text,"Original"],["persist chosen params",updated?.[0].simulationState.params.reuse,60],
 ["no mutation",Object.hasOwn(m,"simulationState"),false],["other message untouched",updated?.[1]===rows[1],true],["restore",savedSimulationParams(v,s)?.tokens,500],
 ["missing params",makeSimulationState(v,{tasks:200,reuse:60}),null],["extra action",makeSimulationState(v,{...p,action:"send"}),null],["NaN",makeSimulationState(v,{...p,tasks:NaN}),null],["out of range",makeSimulationState(v,{...p,reuse:101}),null],
 ["fractional task count",makeSimulationState(v,{...p,tasks:2.5}),null],["string number",makeSimulationState(v,{...p,tasks:"200"}),null],["bool number",makeSimulationState(v,{...p,tasks:true}),null],["wrong model",savedSimulationParams(v,{...s,model:"projectile"}),null],
 ["wrong version",savedSimulationParams(v,{...s,version:2}),null],["extra state field",savedSimulationParams(v,{...s,token:"secret"}),null],["non-simulation",makeSimulationState({...v,type:"diagram"},p),null],
 ["missing id",prepareSimulationSave(rows,"missing",p),null],["duplicate id",prepareSimulationSave([m,m],"one",p),null],["user role",prepareSimulationSave([{...m,role:"user"}],"one",p),null],
 ["compound range",makeSimulationState({version:1,type:"simulation",title:"Juros",model:"compound",params:{principal:1000,rate:5,years:10}},{principal:100,rate:-20,years:40})?.params.years,40],
 ["projectile range",makeSimulationState({version:1,type:"simulation",title:"Lançamento",model:"projectile",params:{speed:20,angle:45,gravity:9.8}},{speed:100,angle:85,gravity:30})?.params.speed,100]
 ];
}
for(const [name,actual,expected] of fixtures())test(name,()=>assert.equal(actual,expected));
