// Read-only, session-bounded evidence. No authority or factual promotion.
export function summarizeCognitiveReceipts(taskId,events){
 if(typeof taskId!=="string"||!taskId||!Array.isArray(events))return [];
 const rows=events.filter(e=>e?.task_id===taskId&&Number.isFinite(e.timestamp)).slice().sort((a,b)=>a.timestamp-b.timestamp);
 let plan=null,study=null,stored=null,terminal=null;
 for(const e of rows){
  if(e.source==="BrainnetBridge._vehicle_chat"&&e.evidence_version===1){
   if(e.kind==="expression_plan_started"&&e.state==="PLAN_STARTED")plan={id:"plan",label:"Construção do plano iniciada",detail:"Sem confirmação de conclusão neste registro."};
   if(e.kind==="expression_plan_built"&&e.state==="PLAN_BUILT")plan={id:"plan",label:"Plano de expressão construído",detail:"Não confirma a exatidão do conteúdo nem a execução."};
   if(e.kind==="expression_plan_failed"&&e.state==="PLAN_FAILED")plan={id:"plan",label:"Construção do plano não concluída",detail:"Outra rota pode ter sido utilizada."};
   if(e.kind==="source_study_started"&&e.state==="STUDY_STARTED")study={id:"study",label:"Estudo de fonte iniciado",detail:"O início não comprova aprendizagem."};
   if(e.kind==="study_proposals_stored"&&e.state==="PROPOSALS_STORED"&&e.facts_verified===false&&Number.isSafeInteger(e.units_added)&&e.units_added>0&&e.units_added<=1000000)stored={id:"stored",label:"Propostas armazenadas",detail:`Último recibo: ${e.units_added} unidades novas; fatos não verificados. Não é o total da tarefa.`};
  }
  if(e.source==="BrainnetBridge.send_command"&&e.kind==="task_finished"){
   const labels={FINISHED:"Tarefa retornou",INCOMPLETE:"Resultado incompleto",WAITING_AUTHORIZATION:"Autorização pendente",PENDING:"Operações pendentes",CANCEL_REQUESTED:"Interrupção solicitada"};
   if(Object.hasOwn(labels,e.state))terminal={id:"terminal",label:labels[e.state],detail:"O estado de término não comprova o objetivo."};
  }
 }
 return [plan,study,stored,terminal].filter(Boolean);
}
