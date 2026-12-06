/* Read-only projection of existing events; no inferred cognitive stages. */
export function describeActivity({pending,stopping,taskId,events,stream}={}){
 const state=(id,label,detail)=>({id,label,detail});
 if(stopping)return state("waiting","Interrupção solicitada","Aguardando confirmação do Kernel.");
 if(!pending)return state("idle","Repouso","Nenhuma resposta pendente nesta conversa.");
 const last=taskId&&Array.isArray(events)?events.filter(e=>e?.task_id===taskId&&Number.isFinite(e.timestamp)).reduce((a,b)=>!a||b.timestamp>=a.timestamp?b:a,null):null;
 if(!last)return state("waiting","Aguardando Kernel","A etapa cognitiva ainda não foi confirmada.");
 if(last.kind==="task_finished"){
  if(last.state==="WAITING_AUTHORIZATION")return state("waiting","Aguardando autorização","A tarefa retornou uma solicitação de autorização.");
  if(last.state==="INCOMPLETE")return state("blocked","Resultado incompleto","O Kernel não confirmou a conclusão.");
  if(last.state==="CANCEL_REQUESTED")return state("waiting","Interrupção solicitada","Aguardando confirmação do encerramento.");
  if(last.state==="PENDING")return state("waiting","Atividade pendente","O Kernel informou operações pendentes.");
  if(last.state==="FINISHED")return state("returning","Recebendo resultado","A tarefa retornou; efeito ou objetivo não necessariamente verificado.");
 }
 if(last.kind==="inference_error"&&last.state==="INFERENCE_FAILED")return state("blocked","Falha de inferência","O modelo registrou um erro; resultado da tarefa ainda não confirmado.");
 if(last.kind==="inference_completed"&&last.state==="INFERENCE_FINISHED")return state("returning","Inferência concluída","Aguardando resultado da tarefa.");
 if(last.kind==="model_selected"&&last.state==="INFERENCE_RUNNING")return state("inference","Inferência",typeof last.model==="string"&&last.model?`Modelo: ${last.model}`:"Modelo em processamento.");
 if(last.kind==="task_started"&&last.state==="PROCESSING")return state("working","Processando solicitação","O Kernel iniciou a tarefa; etapa específica não informada.");
 return state("waiting","Atividade em andamento","Evento recebido; etapa cognitiva não classificada.");
}
