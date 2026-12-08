// Local GUI-only contract; no transport or action privileges.
export const MAX_QUEUE=50;
export const MAX_MESSAGE=12000;
const completed=new Set(["CONVERSATION","EFFECT_VERIFIED","OBSERVED","CONFIGURED","AVAILABLE","MOAC_RECALL","LAB_ASSUMED_IN_SCOPE","LAB_DECLARED_IN_SCOPE","LAB_STATUS","LAB_OK"]);
const resumableFailure=new Set(["UNAVAILABLE","TARGET_REQUIRED","UNSUPPORTED","FAILED","LAB_UNSUPPORTED"]);
export function validateMessageQueue(values){
  if(!Array.isArray(values)||values.length<1||values.length>MAX_QUEUE)return {ok:false,error:"Escolha entre 1 e 50 mensagens."};
  if(values.some(x=>typeof x!=="string"||!x.trim()||x.length>MAX_MESSAGE||/^\/fila\s*$/i.test(x.trim())))return {ok:false,error:"Preencha todas as mensagens (até 12.000 caracteres); /fila não pode ser incluído na fila."};
  return {ok:true,messages:values.map(x=>x.trim())};
}
export function queueMayContinue(result,stopOnFailure=true){
  if(!result||typeof result.status!=="string"||result.error||result.pending_operation_id)return false;
  // SharedTaskBudget.snapshot emits an integer count, not a list.
  // Preserve support for a legacy list; unknown explicit values are unsafe.
  const inflight=result.task_budget?.inflight;
  if(inflight!==undefined && !(inflight===0 || (Array.isArray(inflight)&&inflight.length===0)))return false;
  // A confirmed local effect does not override explicit failure of the goal.
  if(result.dispatched===true&&(result.goal_verified===false||result.sucesso_real===false))return false;
  if(completed.has(result.status))return true;
  return !stopOnFailure&&resumableFailure.has(result.status)&&result.dispatched!==true;
}
