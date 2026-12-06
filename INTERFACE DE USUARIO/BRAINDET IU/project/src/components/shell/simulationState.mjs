import {validVisual} from "./visualSchema.mjs";
// User-chosen numeric state only; never an action or new source of authority.
export function makeSimulationState(visual,params){
 if(!visual||visual.type!=="simulation"||!validVisual(visual)||!params||typeof params!=="object"||Array.isArray(params))return null;
 const keys=Object.keys(visual.params);
 if(Object.keys(params).length!==keys.length||!keys.every(k=>Object.hasOwn(params,k)))return null;
 const candidate=Object.fromEntries(keys.map(k=>[k,params[k]]));
 if(!validVisual({...visual,params:candidate}))return null;
 return {version:1,model:visual.model,params:candidate};
}
export function savedSimulationParams(visual,state){
 if(!state||typeof state!=="object"||Array.isArray(state)||Object.keys(state).length!==3||!["version","model","params"].every(k=>Object.hasOwn(state,k))||state.version!==1||state.model!==visual?.model)return null;
 return makeSimulationState(visual,state.params)?.params??null;
}
export function prepareSimulationSave(messages,id,params){
 if(!Array.isArray(messages)||typeof id!=="string"||!id||messages.filter(m=>m?.id===id).length!==1)return null;
 const message=messages.find(m=>m.id===id);
 if(message.role!=="ai")return null;
 const simulationState=makeSimulationState(message.visual,params);
 if(!simulationState)return null;
 return messages.map(m=>m===message?{...m,simulationState}:m);
}
