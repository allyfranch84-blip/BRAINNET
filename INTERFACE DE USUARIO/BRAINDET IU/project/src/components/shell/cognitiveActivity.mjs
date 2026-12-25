/* Read-only projection of existing task and accepted stream evidence. */
export function describeActivity({pending,stopping,taskId,events,stream,task}={}){
 const state=(id,label,detail)=>({id,label,detail});
 if(stopping)return state("waiting","Interrupção solicitada","Aguardando confirmação do Kernel.");
 if(!pending)return state("idle","Repouso","Nenhuma resposta pendente nesta conversa.");
 if(!taskId)return state("waiting","Aguardando Kernel","A etapa cognitiva ainda não foi confirmada.");
 const last=Array.isArray(events)?events.filter(e=>e?.task_id===taskId&&Number.isFinite(e.timestamp)).reduce((a,b)=>!a||b.timestamp>=a.timestamp?b:a,null):null;
 const correlatedTask=task?.budget?.task_id===taskId?task:null;
 const phase=correlatedTask?.phase;
 const finalPhase=last?.kind==="task_finished"?last.state:phase;
 if(phase==="ERROR")return state("blocked","Falha na tarefa","O Kernel reportou erro; resultado não confirmado.");
 if(phase==="CANCEL_REQUESTED"||finalPhase==="CANCEL_REQUESTED")return state("waiting","Interrupção solicitada","Aguardando confirmação do encerramento.");
 if(finalPhase==="WAITING_AUTHORIZATION")return state("waiting","Aguardando autorização","A tarefa retornou uma solicitação de autorização.");
 if(finalPhase==="INCOMPLETE")return state("blocked","Resultado incompleto","O Kernel não confirmou a conclusão.");
 if(finalPhase==="PENDING")return state("waiting","Atividade pendente","O Kernel informou operações pendentes.");
 if(finalPhase==="FINISHED"){
  const result=last?.kind==="task_finished"?last.result_status:correlatedTask?.result_status;
  if(result==="BUDGET_EXHAUSTED")return state("blocked","Limite atingido","O orçamento da tarefa se esgotou.");
  // FINISHED is the end of a call, not a successful operational result.
  if(result==="CANCELLED"||result==="CANCELLED_OR_EXPIRED")return state("blocked","Tarefa interrompida","O Kernel retornou encerramento; efeitos anteriores não são presumidos revertidos.");
  if(["ACTION_FAILED","ACTION_BLOCKED","FAILED","UNAVAILABLE","CAPABILITY_REQUIRED","CONTEXT_CHANGED","TARGET_CHANGED","MODEL_ROLE_MISMATCH"].includes(result))return state("blocked","Resultado bloqueado ou falho","O Kernel retornou "+result+"; objetivo não confirmado.");
  if(["GOAL_UNVERIFIED","EFFECT_UNVERIFIED","OBSERVATION_UNVERIFIED","PARTIAL_EFFECT_VERIFIED","PARTIAL","PERCEPTION_INCOMPLETE","VISUAL_INCOMPLETE"].includes(result))return state("blocked","Resultado não confirmado","O Kernel retornou "+result+"; a conclusão integral não foi verificada.");
  return state("returning","Recebendo resultado","A tarefa retornou; efeito ou objetivo não necessariamente verificado.");
 }
 if(last?.kind==="perception_route"){
  const model=typeof last.model==="string"&&last.model?last.model:null;
  const detail=[model?"Modelo: "+model:null,last.summary||last.stage].filter(Boolean).join(" · ");
  if(last.state==="INFERENCE_RUNNING")return state("inference","Inferência visual",detail);
  if(last.state==="PROCESSING")return state("working","Processamento visual",detail);
  if(["INFERENCE_FINISHED","OBSERVED","VISUAL_HYPOTHESIS"].includes(last.state))return state("returning","Evidência visual recebida",detail);
  if(["INFERENCE_FAILED","INCOMPLETE","VISUAL_UNAVAILABLE","VISUAL_BUSY","VISUAL_RESOURCE_PRESSURE","BUDGET_INSUFFICIENT","INVALID_VISUAL_DESCRIPTION"].includes(last.state))return state("working","Rota visual incompleta",detail);
  return state("working","Etapa visual",detail);
 }
 if(last?.kind==="inference_error"&&last.state==="INFERENCE_FAILED")return state("blocked","Falha de inferência","O modelo registrou um erro; resultado da tarefa ainda não confirmado.");
 if(last?.kind==="inference_completed"&&last.state==="INFERENCE_FINISHED")return state("returning","Inferência concluída","Aguardando resultado da tarefa.");
 // stream is the existing reducer's accepted stream keyed by taskId at the caller.
 // No cross-channel time ordering, no conclusions about internal thought or recall.
 if(stream?.state==="ERROR")return state("blocked","Falha no fluxo","O canal de expressão reportou erro; tarefa não confirmada.");
 if(stream?.state==="CANCEL_REQUESTED")return state("waiting","Interrupção solicitada","O canal de expressão reportou cancelamento solicitado.");
 if(stream?.gap)return state("waiting","Fluxo parcial","Há uma lacuna na sequência de mensagens recebidas.");
 if(stream?.state==="STREAMING"&&typeof stream.content==="string"&&stream.content.trim()){
  if(stream.source==="MOACVehicle")return state("procedural","Expressão procedural","Prévia do veículo recebida; relações ainda não verificadas.");
  if(stream.source==="HTTPInferenceBackend")return state("expression","Expressão neural","Trechos de resposta recebidos do modelo.");
  if(stream.source==="MOACMemory"&&last?.kind!=="model_selected")return state("memory","Expressão de memória","Trechos recebidos do canal MOACMemory; exatidão não confirmada.");
 }
 if(last?.kind==="reasoning_recovery"&&last.state==="PROCESSING")return state("working","Recuperando resposta",last.summary||"Nova inferência após término confirmado.");
 if((stream?.state==="STREAMING"&&stream.thinking?.trim())||last?.kind==="native_deliberation")return state("inference","Deliberação neural recebida",last?.model?"Modelo: "+last.model+" · aguardando texto final.":"O modelo local emitiu deliberação; aguardando texto final.");
 if(last?.kind==="model_selected"&&last.state==="INFERENCE_RUNNING")return state("inference","Inferência",typeof last.model==="string"&&last.model?`Modelo: ${last.model}`:"Modelo em processamento.");
 if(last?.kind==="task_started"&&last.state==="PROCESSING")return state("working","Processando solicitação","O Kernel iniciou a tarefa; etapa específica não informada.");
 if(last)return state("waiting","Atividade em andamento","Evento recebido; etapa cognitiva não classificada.");
 return state("waiting","Aguardando Kernel","A etapa cognitiva ainda não foi confirmada.");
}

// Actual aios:task phases emitted by BrainnetBridge.send_command. Only a
// PROCESSING event can establish an active ID; terminal events are scoped.
export function taskEventTarget(activeId,value){
 const id=value?.budget?.task_id;
 if(typeof id!=="string"||!id||!["PROCESSING","FINISHED","ERROR","PENDING","CANCEL_REQUESTED","WAITING_AUTHORIZATION","INCOMPLETE"].includes(value.phase))return null;
 return value.phase==="PROCESSING"||activeId===id?id:null;
}

export function reportedTokenCount(value){
 return Number.isSafeInteger(value)&&value>=0?value:undefined;
}

// The actual send_command producer binds OC.1 to task_budget.task_id.
// Never attach a foreign task's trajectory to either response format.
// Read the actual task budget receipt, never estimate missing token counts.
// A malformed aggregate is unavailable rather than a claimed total.
export function neuralCostReceipt(value){
 if(value?.schema!=="brainnet.neural_cost.v1"||typeof value.complete!=="boolean")return undefined;
 const keys=["inference_operations","untracked_inference_reservations","tool_operations","input_reported_operations","output_reported_operations","unconfirmed_operations"];
 if(keys.some(k=>reportedTokenCount(value[k])===undefined))return undefined;
 const n=value.inference_operations,i=value.input_reported_operations,o=value.output_reported_operations;
 if(i>n||o>n||value.unconfirmed_operations>n)return undefined;
 for(const [count,key] of [[i,"input_subtotal"],[o,"output_subtotal"]]){
  if(count===0?value[key]!==null:reportedTokenCount(value[key])===undefined)return undefined;
 }
 const complete=n>0&&value.untracked_inference_reservations===0&&value.unconfirmed_operations===0&&i===n&&o===n;
 if(value.complete!==complete)return undefined;
 if(complete){
  if(reportedTokenCount(value.total_tokens)===undefined||value.total_tokens!==value.input_subtotal+value.output_subtotal)return undefined;
 }else if(value.total_tokens!==null)return undefined;
 return {schema:value.schema,...Object.fromEntries(keys.map(k=>[k,value[k]])),
  input_subtotal:value.input_subtotal,output_subtotal:value.output_subtotal,complete,total_tokens:value.total_tokens};
}

export function correlatedResultTrace(result){
 const taskId=result?.task_budget?.task_id;
 const trace=result?.cognitive_trace;
 if(typeof taskId!=="string"||!taskId||trace?.task_id!==taskId||trace.schema!=="OC.1")return undefined;
 const cost=neuralCostReceipt(result.task_budget.neural_cost);
 // Discard an unvalidated aggregate already present in a trace; the
 // correlated task budget is the source of truth for this projection.
 if(!cost&&!Object.prototype.hasOwnProperty.call(trace.budget||{},"neural_cost"))return trace;
 const {neural_cost:ignored,...budget}=trace.budget||{};
 return {...trace,budget:{...budget,...(cost?{neural_cost:cost}:{})}};
}

// Use the current call receipt, not the preceding generation's telemetry.
export function longResultFields(result, durationMs){
 const taskId=result?.task_budget?.task_id;
 return {
  text:result.reply, taskId, longDone:true, longTaskId:result.long_task_id,
  longResumable:["PARTIAL_ERROR","CANCELLED"].includes(result.status),
  resultStatus:result.status,
  durationMs:Number.isFinite(durationMs)&&durationMs>=0?durationMs:undefined,
  cognitiveTrace:correlatedResultTrace(result)
 };
}
