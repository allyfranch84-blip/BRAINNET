// MOAC stream reducer and bounded presentation pacing.
// The authoritative answer still comes from send_command.
export function acceptStream(existing, detail, startedAt) {
  if (!detail || typeof detail.message_id !== "string" ||
      !Number.isInteger(detail.sequence) || detail.sequence < 0 ||
      !["THINKING","CONTENT","OPERATIONAL"].includes(detail.channel) ||
      typeof detail.text !== "string") return existing;
  const replacement=existing && existing.messageId!==detail.message_id &&
    detail.source==="HTTPInferenceBackend" &&
    (existing.source==="MOACVehicle" || (existing.source==="HTTPInferenceBackend" && existing.state==="ERROR" && !existing.content.trim())) &&
    detail.replace===true && detail.sequence===0;
  if (existing && existing.messageId!==detail.message_id && !replacement) return existing;
  const current=(!existing||replacement)
    ? {messageId:detail.message_id,source:detail.source,sequence:-1,thinking:"",content:"",
       priorThinking:replacement&&existing.thinking?{model:existing.thinkingModel,text:existing.thinking}:null,
       gap:false,startedAt:existing?.startedAt??startedAt}
    : existing;
  if (detail.sequence<=current.sequence) return existing;
  // The producer can report a late error after COMPLETED (e.g. empty final
  // result); the MOAC preview exception is emitted by the HTTP backend.
  const failure=detail.channel==="OPERATIONAL" && detail.text==="" &&
    ["ERROR","CANCEL_REQUESTED"].includes(detail.state);
  const previewFailure=current.source==="MOACVehicle" &&
    detail.source==="HTTPInferenceBackend" && failure;
  if (current.source!==detail.source && !previewFailure) return existing;
  if (["ERROR","CANCEL_REQUESTED"].includes(current.state)) return existing;
  if (current.state==="COMPLETED" && !failure) return existing;
  const gap=current.gap||detail.sequence!==current.sequence+1;
  const updated={...current,sequence:detail.sequence,gap,state:detail.state};
  if (!gap && detail.channel==="CONTENT") updated.content+=detail.text;
  if (!gap && detail.channel==="THINKING") {
    updated.thinking=(updated.thinking+detail.text).slice(0,24000);
    if(typeof detail.model==="string") updated.thinkingModel=detail.model;
  }
  return updated;
}

export const PREVIEW_MARKER="*Prévia procedural em construção; relações ainda não verificadas. A resposta final pode substituí-la.*\n\n";
export function visibleStreamText(content="") {
  return content.startsWith(PREVIEW_MARKER)?content.slice(PREVIEW_MARKER.length):content;
}

// Persist only the correlated content channel. Thinking is not an answer.
export function interruptedStreamMessage(stream,taskId) {
  if (typeof taskId !== "string" || !taskId || typeof stream?.content !== "string") return null;
  if (!visibleStreamText(stream.content).trim()) return null;
  const preview=stream.source==="MOACVehicle" || stream.content.startsWith(PREVIEW_MARKER);
  const note=preview?"Prévia procedural interrompida; conteúdo não verificado.":"Resposta interrompida pelo usuário; conteúdo parcial.";
  return {role:"ai",taskId,resultStatus:"CANCELLED",text:stream.content+"\n\n*"+note+"*"};
}

export function nextVisibleText(shown,target,reduced=false) {
  if (reduced || shown===target) return target;
  const prefix=target.startsWith(shown)?shown:"";
  const remaining=target.length-prefix.length;
  if (remaining<=0) return target;
  // Backlog-adaptive pacing, no fixed per-character delay. Avoid splitting
  // a UTF-16 surrogate pair; the kernel never waits for presentation.
  let end=Math.min(target.length,prefix.length+Math.max(24,Math.ceil(remaining/4)));
  if (end<target.length && /[\uD800-\uDBFF]/.test(target[end-1])) end++;
  return target.slice(0,end);
}

export function finalSeed(text,live) {
  if (!live) return "";
  return text.startsWith(live)?live:text;
}
