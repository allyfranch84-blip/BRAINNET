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
export function correlatedResultTrace(result){
 const taskId=result?.task_budget?.task_id;
 const trace=result?.cognitive_trace;
 return typeof taskId==="string"&&taskId&&trace?.task_id===taskId&&trace.schema==="OC.1"?trace:undefined;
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
