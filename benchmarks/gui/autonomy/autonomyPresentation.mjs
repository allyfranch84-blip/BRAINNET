// Proposal for UI presentation only. Never an authority validator.
const modeLabels=Object.freeze({"SUPERVISED":"Supervisão","OBSERVE":"Somente observação","DELEGATED":"Autonomia delegada"});
function boundedList(v){return Array.isArray(v)&&v.length>0&&v.length<=32&&v.every(x=>typeof x==="string"&&x.trim().length>0&&x.length<=180)}
export function presentMode(snapshot,now){
 const unknown={kind:"unknown",label:"Modo não confirmado",detail:"Aguardando estado válido do Kernel."};
 if(!snapshot||snapshot.schema!==1||snapshot.state!=="CONFIRMED"||!Number.isSafeInteger(snapshot.revision)||snapshot.revision<0||!Object.hasOwn(modeLabels,snapshot.mode))return unknown;
 if(snapshot.mode!=="DELEGATED")return {kind:"confirmed",label:modeLabels[snapshot.mode],detail:"Modo reportado pelo Kernel.",revision:snapshot.revision};
 const s=snapshot.scope;
 if(!s||!boundedList(s.tasks)||!boundedList(s.channels)||!boundedList(s.accounts)||!boundedList(s.recipients)||!boundedList(s.operations)||!boundedList(s.dataLimits)||!boundedList(s.resourceLimits)||!Number.isFinite(s.expiresAtMs)||!Number.isFinite(now))return unknown;
 if(s.expiresAtMs<=now)return {kind:"expired",label:"Delegação expirada",detail:"Não apresentar a concessão como ativa. Aguardar atualização do Kernel.",revision:snapshot.revision};
 return {kind:"confirmed",label:modeLabels.DELEGATED,detail:"Escopo e validade reportados pelo Kernel.",revision:snapshot.revision,scope:{tasks:[...s.tasks],channels:[...s.channels],accounts:[...s.accounts],recipients:[...s.recipients],operations:[...s.operations],dataLimits:[...s.dataLimits],resourceLimits:[...s.resourceLimits],expiresAtMs:s.expiresAtMs}};
}
export function presentRequest(request,receipt,snapshot,now){
 if(!request||typeof request.id!=="string"||!request.id||!["PAUSE","REVOKE"].includes(request.kind)||!Number.isSafeInteger(request.revision)||request.revision<0)return {kind:"none",label:"Nenhuma solicitação"};
 const name=request.kind==="PAUSE"?"Pausa":"Revogação";
 const waiting={kind:"pending",label:name+" solicitada · aguardando confirmação"};
 if(!receipt||receipt.schema!==1||receipt.requestId!==request.id||receipt.kind!==request.kind||receipt.requestRevision!==request.revision)return waiting;
 if(receipt.state==="REJECTED")return {kind:"rejected",label:name+" não confirmada pelo Kernel"};
 if(receipt.state!=="CONFIRMED"||!Number.isSafeInteger(receipt.revision)||receipt.revision<=request.revision)return waiting;
 const mode=presentMode(snapshot,now);
 if(mode.kind!=="confirmed"||mode.revision!==receipt.revision||snapshot.mode==="DELEGATED")return {kind:"uncertain",label:name+" com recibo; estado resultante não confirmado"};
 return {kind:"confirmed",label:name+" confirmada pelo Kernel"};
}
