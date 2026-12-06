import test from "node:test";
import assert from "node:assert/strict";
import {presentMode,presentRequest} from "./autonomyPresentation.mjs";
function fixtures(){
 const scope={tasks:["Responder perguntas habituais"],channels:["chat interno"],accounts:["conta de teste"],recipients:["interlocutor de teste"],operations:["resposta"],dataLimits:["sem dados privados"],resourceLimits:["orçamento de teste"],expiresAtMs:2000};
 const snap={schema:1,state:"CONFIRMED",revision:4,mode:"DELEGATED",scope};
 const supervised={schema:1,state:"CONFIRMED",revision:5,mode:"SUPERVISED"};
 const request={id:"r1",kind:"REVOKE",revision:4};
 const receipt={schema:1,requestId:"r1",kind:"REVOKE",requestRevision:4,revision:5,state:"CONFIRMED"};
 const m=(v,t=1000)=>presentMode(v,t);const r=(req,rec,s=supervised)=>presentRequest(req,rec,s,1000);
 return [
 ["missing snapshot",m(null).kind,"unknown"],["unsupported schema",m({...snap,schema:2}).kind,"unknown"],["unconfirmed",m({...snap,state:"PENDING"}).kind,"unknown"],
 ["invalid revision",m({...snap,revision:-1}).kind,"unknown"],["unknown mode",m({...snap,mode:"ADMIN"}).kind,"unknown"],["supervision",m(supervised).label,"Supervisão"],
 ["observe",m({...supervised,mode:"OBSERVE"}).label,"Somente observação"],["delegated",m(snap).kind,"confirmed"],["scope missing",m({...snap,scope:null}).kind,"unknown"],
 ["empty recipient",m({...snap,scope:{...scope,recipients:[]}}).kind,"unknown"],["scope type",m({...snap,scope:{...scope,operations:"all"}}).kind,"unknown"],
 ["invalid expiry",m({...snap,scope:{...scope,expiresAtMs:Infinity}}).kind,"unknown"],["clock missing",presentMode(snap).kind,"unknown"],["expired",m(snap,2000).kind,"expired"],
 ["no request",r(null,null).kind,"none"],["invalid request",r({...request,kind:"SEND"},receipt).kind,"none"],["no receipt",r(request,null).kind,"pending"],
 ["wrong id",r(request,{...receipt,requestId:"r2"}).kind,"pending"],["wrong action",r(request,{...receipt,kind:"PAUSE"}).kind,"pending"],
 ["wrong revision",r(request,{...receipt,requestRevision:3}).kind,"pending"],["stale receipt",r(request,{...receipt,revision:4}).kind,"pending"],
 ["rejected",r(request,{...receipt,state:"REJECTED"}).kind,"rejected"],["no new snapshot",r(request,receipt,null).kind,"uncertain"],
 ["still delegated",r(request,receipt,{...snap,revision:5}).kind,"uncertain"],["different snapshot revision",r(request,receipt,{...supervised,revision:6}).kind,"uncertain"],
 ["revocation confirmed",r(request,receipt).kind,"confirmed"],["pause confirmed",r({...request,kind:"PAUSE"},{...receipt,kind:"PAUSE"},{...supervised,mode:"OBSERVE"}).kind,"confirmed"]
 ];
}
for(const [name,actual,expected] of fixtures())test(name,()=>assert.equal(actual,expected));
