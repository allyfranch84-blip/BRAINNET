// Separate task/inference keyed presentation; never becomes answer content.
export function acceptNativeThinking(previous,d){
 if(!d||typeof d.task_id!=="string"||typeof d.inference_id!=="string"||typeof d.text!=="string"||typeof d.model!=="string"||typeof d.stage!=="string"||!Number.isInteger(d.sequence)||d.sequence<0||!["STREAMING","COMPLETED","INCOMPLETE"].includes(d.state))return previous;
 const stages=previous[d.task_id]||[];
 const existing=stages.find(s=>s.id===d.inference_id);
 if(existing&&(existing.state!=="STREAMING"||d.sequence<=existing.sequence))return previous;
 const next={id:d.inference_id,model:d.model,stage:d.stage,sequence:d.sequence,state:d.state,
 text:((existing?.text||"")+d.text).slice(0,24000),truncated:!!d.truncated||!!existing?.truncated,
 gap:!!existing?.gap||d.sequence!==(existing?.sequence??-1)+1};
 const keys=Object.keys(previous).filter(k=>k!==d.task_id).slice(-19);
 return {...Object.fromEntries(keys.map(k=>[k,previous[k]])),[d.task_id]:[...stages.filter(s=>s.id!==next.id),next].slice(-8)};
}
