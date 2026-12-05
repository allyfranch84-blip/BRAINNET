import React,{useState} from "react";
import {MAX_QUEUE,MAX_MESSAGE,validateMessageQueue} from "./messageQueue.mjs";

const button={border:"1px solid var(--edge)",borderRadius:8,padding:"5px 9px",background:"var(--chip)",color:"var(--text)",fontSize:12};
export default function MessageQueuePanel({running,result,disabled,onRun,onCancel,onClose}){
  const [drafts,setDrafts]=useState(["",""]);
  const [count,setCount]=useState("2");
  const [stopOnFailure,setStopOnFailure]=useState(true);
  const [notice,setNotice]=useState("");
  const resize=()=>{
    const n=Number(count);
    if(!Number.isInteger(n)||n<1||n>MAX_QUEUE){setNotice("Escolha uma quantidade de 1 a "+MAX_QUEUE+".");return;}
    if(n<drafts.length&&drafts.slice(n).some(x=>x.trim())){setNotice("Remova as mensagens preenchidas individualmente para evitar perda de texto.");return;}
    setDrafts(old=>Array.from({length:n},(_,i)=>old[i]||""));setNotice("");
  };
  const move=(i,delta)=>setDrafts(old=>{const next=[...old],j=i+delta;if(j<0||j>=next.length)return old;[next[i],next[j]]=[next[j],next[i]];return next;});
  const submit=async()=>{
    const v=validateMessageQueue(drafts);
    if(!v.ok){setNotice(v.error);return;}
    setNotice("");
    if(!await onRun(v.messages,stopOnFailure))setNotice("Fila não iniciada: o chat está ocupado ou indisponível.");
  };
  return <section role="dialog" aria-label="Fila de mensagens" style={{position:"absolute",bottom:"100%",left:0,right:0,zIndex:80,background:"var(--surface, var(--glass))",backdropFilter:"blur(24px)",border:"1px solid var(--edge)",borderRadius:16,padding:14,boxShadow:"0 12px 40px #0006",color:"var(--text)",maxHeight:"min(65vh,520px)",display:"flex",flexDirection:"column",gap:10}}>
    <header style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><strong>Fila de mensagens</strong><button type="button" style={button} onClick={onClose} aria-label="Fechar fila">×</button></header>
    <small style={{opacity:.75}}>Envio sequencial na conversa atual. A próxima mensagem começa após a resposta da anterior.</small>
    {!running&&<div style={{display:"flex",alignItems:"center",gap:8,flexWrap:"wrap"}}>
      <label>Quantidade <input aria-label="Quantidade de mensagens" type="number" min={1} max={MAX_QUEUE} value={count} onChange={e=>setCount(e.target.value)} style={{...button,width:64}}/></label>
      <button type="button" style={button} onClick={resize}>Aplicar</button>
      <button type="button" style={button} disabled={drafts.length>=MAX_QUEUE} onClick={()=>{setCount(String(drafts.length+1));setDrafts([...drafts,""]);}}>+ Mensagem</button>
    </div>}
    <div style={{overflowY:"auto",minHeight:70,display:"flex",flexDirection:"column",gap:8}}>
      {running?result?.rows.map((r,i)=><div key={i} style={{border:"1px solid var(--edge)",borderRadius:8,padding:8}}><small>{i+1} · {r.status}{Number.isFinite(r.durationMs)?" · "+r.durationMs+" ms":""}</small><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:12}}>{r.text}</p></div>):drafts.map((text,i)=><div key={i} style={{display:"flex",flexDirection:"column",gap:4}}>
        <div style={{display:"flex",gap:5,alignItems:"center"}}><label htmlFor={"bn-queue-"+i} style={{flex:1,fontSize:12}}>Mensagem {i+1}</label>
          <button type="button" style={button} aria-label={"Subir mensagem "+(i+1)} disabled={i===0} onClick={()=>move(i,-1)}>↑</button>
          <button type="button" style={button} aria-label={"Descer mensagem "+(i+1)} disabled={i===drafts.length-1} onClick={()=>move(i,1)}>↓</button>
          <button type="button" style={button} aria-label={"Remover mensagem "+(i+1)} disabled={drafts.length===1} onClick={()=>{setCount(String(drafts.length-1));setDrafts(old=>old.filter((_,j)=>i!==j));}}>×</button>
        </div>
        <textarea id={"bn-queue-"+i} aria-label={"Mensagem "+(i+1)} value={text} rows={2} maxLength={MAX_MESSAGE} onChange={e=>setDrafts(old=>old.map((v,j)=>i===j?e.target.value:v))} placeholder="Escreva a mensagem..." style={{...button,resize:"vertical",width:"100%",fontSize:13}}/>
      </div>)}
    </div>
    {notice&&<small role="alert">{notice}</small>}
    {result&&!running&&<div role="status" style={{fontSize:12}}>Última fila: {result.status} · {result.rows.filter(r=>r.status!=="NOT_SENT"&&r.status!=="QUEUED").length}/{result.rows.length} enviadas.
      {result.rows.some(r=>r.status==="NOT_SENT")&&<button type="button" style={button} onClick={()=>{const rest=result.rows.filter(r=>r.status==="NOT_SENT").map(r=>r.text);setDrafts(rest);setCount(String(rest.length));}}>Carregar restantes</button>}
    </div>}
    <footer style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:8,flexWrap:"wrap"}}>
      {!running&&<label style={{fontSize:12}}><input type="checkbox" checked={stopOnFailure} onChange={e=>setStopOnFailure(e.target.checked)}/> Parar em caso de falha</label>}
      {running?<button type="button" style={button} onClick={onCancel}>Cancelar fila</button>:<button type="button" style={{...button,borderColor:"var(--cyan)",fontWeight:600}} disabled={disabled} onClick={submit}>Enviar {drafts.length} mensagens</button>}
    </footer>
  </section>;
}
