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
  return state("returning","Recebendo resultado","A tarefa retornou; efeito ou objetivo não necessariamente verificado.");
 }
 if(last?.kind==="inference_error"&&last.state==="INFERENCE_FAILED")return state("blocked","Falha de inferência","O modelo registrou um erro; resultado da tarefa ainda não confirmado.");
 if(last?.kind==="inference_completed"&&last.state==="INFERENCE_FINISHED")return state("returning","Inferência concluída","Aguardando resultado da tarefa.");
 // Failures and cancellation must not be obscured by an earlier cognitive receipt.
 if(stream?.state==="ERROR")return state("blocked","Falha no fluxo","O canal de expressão reportou erro; tarefa não confirmada.");
 if(stream?.state==="CANCEL_REQUESTED")return state("waiting","Interrupção solicitada","O canal de expressão reportou cancelamento solicitado.");
 // A named producer boundary is evidence of an operation, not a claim of truth.
 if(last?.source==="BrainnetBridge._vehicle_chat"&&last.evidence_version===1){
  if(last.kind==="expression_plan_started"&&last.state==="PLAN_STARTED")return state("planning","Plano de expressão","Início registrado da construção do plano a partir da memória.");
  if(last.kind==="expression_plan_built"&&last.state==="PLAN_BUILT")return state("planning","Plano de expressão construído","Construção retornou; conteúdo e objetivo não verificados.");
  if(last.kind==="expression_plan_failed"&&last.state==="PLAN_FAILED")return state("waiting","Plano não concluído","A construção falhou; outra rota pode ser utilizada.");
  if(last.kind==="source_study_started"&&last.state==="STUDY_STARTED")return state("study","Estudo de fonte","Início registrado do estudo; aprendizagem ainda não confirmada.");
  if(last.kind==="study_proposals_stored"&&last.state==="PROPOSALS_STORED"&&last.facts_verified===false&&Number.isSafeInteger(last.units_added)&&last.units_added>0&&last.units_added<=1000000)return state("learning_receipt","Propostas registradas",last.units_added+" unidades novas armazenadas; fatos não verificados.");
 }
 // stream is the existing reducer's accepted stream keyed by taskId at the caller.
 // No cross-channel time ordering, no conclusions about internal thought or recall.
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
