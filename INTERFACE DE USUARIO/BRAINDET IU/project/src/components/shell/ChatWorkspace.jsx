
import React,{useState,useEffect,useRef,useCallback} from "react";
import {Mic,MicOff,ChevronDown,Plus} from "lucide-react";

const newId=()=>crypto.randomUUID().replaceAll("-","");
export function useChatArchive(kernel,messages,setMessages,pending,executionRef,makeWelcome){
  const [id,setId]=useState(null),[rows,setRows]=useState([]),[folders,setFolders]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(true);
  const [openIds,setOpenIds]=useState([]);
  const ready=useRef(false), active=useRef(null), queue=useRef(Promise.resolve());
  const last=useRef(messages);last.current=messages;
  const saved=useRef(null);
  const writes=useRef(0);
  useEffect(()=>{
    const warn=e=>{if(writes.current|| (active.current&&saved.current!==last.current)){e.preventDefault();e.returnValue="";}};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[]);
  const persist=useCallback((key,data)=>{
    writes.current++;
    const job=queue.current.catch(()=>{}).then(async()=>{
      const r=await kernel.call("workspace_chat_save",key,data);
      if(r?.ok!==true)throw Error(r?.error||"Falha ao salvar conversa");
      if(active.current===key)saved.current=data;
      return r;
    }).finally(()=>{writes.current--;});
    queue.current=job;
    return job;
  },[kernel.call]);
  const refresh=useCallback(async()=>{
    const r=await kernel.call("workspace_chat_list");
    if(r?.ok!==true)throw Error(r?.error||"Arquivo indisponível");
    setRows(r.chats);setFolders(r.folders||[]);
    return r.chats;
  },[kernel.call]);
  const activate=useCallback(async(key)=>{
    const r=await kernel.call("workspace_chat_activate",key);
    if(r?.ok!==true)throw Error(r?.error||"Não foi possível abrir a conversa");
    active.current=key;setId(key);setOpenIds(old=>old.includes(key)?old:[...old,key]);
    const restored=r.messages.length?r.messages:[makeWelcome()];
    last.current=restored;saved.current=restored;setMessages(restored);
    try{localStorage.setItem("bn_active_chat",key);}catch{}
    ready.current=true;
  },[kernel.call,setMessages,makeWelcome]);
  useEffect(()=>{
    if(kernel.bridge!=="pywebview"){setBusy(false);return;}
    let cancelled=false;
    (async()=>{try{
      const list=await refresh();
      if(cancelled)return;
      let old;try{old=localStorage.getItem("bn_active_chat");}catch{}
      await activate(list.find(x=>x.id===old)?.id||list[0]?.id||newId());
    }catch(e){if(!cancelled)setError(String(e.message||e));}
    finally{if(!cancelled)setBusy(false);}})();
    return()=>{cancelled=true;ready.current=false;};
  },[kernel.bridge,refresh,activate]);
  useEffect(()=>{
    if(!id||!ready.current||busy||active.current!==id||messages!==last.current||saved.current===messages)return;
    persist(id,messages).then(refresh).then(()=>setError("")).catch(e=>setError(String(e.message||e)));
  },[id,messages,busy,pending,persist,refresh]);
  // Persist a human turn before inference, and a final reply before releasing
  // the execution lock. The SQLite archive remains the only durable store.
  const append=useCallback(async (key,message)=>{
    if(!ready.current||active.current!==key)throw Error("Conversa não está ativa");
    const row={id:crypto.randomUUID(),timestamp:Date.now(),...message};
    const next=[...last.current,row];
    last.current=next;setMessages(next);
    try{await persist(key,next);}
    catch(e){setError(String(e.message||e));throw e;}
    try{await refresh();setError("");}catch(e){setError("Conversa salva; lista indisponível: "+String(e.message||e));}
    return row;
  },[persist,refresh,setMessages]);
  const retry=useCallback(async()=>{
    if(!ready.current||!active.current)return false;
    try{await persist(active.current,last.current);await refresh();setError("");return true;}
    catch(e){setError(String(e.message||e));return false;}
  },[persist,refresh]);
  const open=useCallback(async key=>{
    if(!ready.current||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping||pending||busy)return false;
    if(key===active.current){setOpenIds(old=>old.includes(key)?old:[...old,key]);return true;}
    ready.current=false;setBusy(true);
    try{
      await persist(active.current,last.current);
      await activate(key);
      await refresh();setError("");return true;
    }catch(e){setError(String(e.message||e));ready.current=true;return false;}
    finally{setBusy(false);}
  },[persist,activate,refresh,pending,busy,executionRef]);
  const manage=useCallback(async(action,...args)=>{
    if(!ready.current||pending||busy||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping)return false;
    ready.current=false;setBusy(true);
    try{
      await persist(active.current,last.current);
      if(action==="delete"&&args[0]===active.current)await activate(newId());
      const result=await kernel.call("workspace_chat_manage",action,...args);
      if(result?.ok!==true)throw Error(result?.error||"Operação indisponível");
      if(action==="fork")await activate(result.id);
      if(action==="delete")setOpenIds(old=>old.filter(key=>key!==args[0]));
      await refresh();setError("");return true;
    }catch(e){setError(String(e.message||e));return false;}
    finally{ready.current=true;setBusy(false);}
  },[kernel.call,persist,activate,refresh,pending,busy,executionRef]);
  const close=useCallback(async key=>{
    if(!ready.current||pending||busy||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping)return false;
    if(key===active.current){
      const next=openIds.filter(x=>x!==key).at(-1);
      if(next){if(!await open(next))return false;}
      else {try{await persist(key,last.current);}catch(e){setError(String(e.message||e));return false;}}
    }
    setOpenIds(old=>old.filter(x=>x!==key));return true;
  },[openIds,open,persist,pending,busy,executionRef]);
  return {id,rows,folders,error,busy,ready,append,retry,open,openIds,close,create:()=>open(newId()),manage,
          fork:index=>manage("fork",active.current,index)};
}
export function ChatArchiveMenu({archive,pending,onNavigate}){
 const [folderName,setFolderName]=useState(""),[confirm,setConfirm]=useState(null),[folderConfirm,setFolderConfirm]=useState(null);
 const blocked=pending||archive.busy||!archive.id;
 const choose=async key=>{if(await archive.open(key))onNavigate?.();};
 const create=async()=>{if(await archive.create())onNavigate?.();};
 const remove=async key=>{if(await archive.manage("delete",key))setConfirm(null);};
 const row=x=><div key={x.id} className="bn-chat-archive-row">
   <div className="bn-archive-line"><button type="button" className="bn-archive-title" draggable={!blocked} onDragStart={e=>{e.dataTransfer.setData("application/x-brainnet-tab",JSON.stringify({kind:"chat",id:x.id}));e.dataTransfer.effectAllowed="copy";}} title={x.title+" · arraste para a barra de abas"} aria-current={x.id===archive.id?"true":undefined} disabled={blocked} onClick={()=>choose(x.id)}>{x.parent_id?"↳ ":""}{x.title}</button>
   <button type="button" className="bn-archive-x" title="Remover conversa" aria-label={"Remover "+x.title} disabled={blocked} onClick={()=>setConfirm(x.id)}>×</button></div>
   {confirm===x.id&&<div className="bn-delete-confirm"><small>Remover esta conversa? As ramificações serão mantidas.</small><button type="button" disabled={blocked} onClick={()=>remove(x.id)}>Remover</button><button type="button" onClick={()=>setConfirm(null)}>Cancelar</button></div>}
   <details><summary aria-label={"Mover "+x.title}>Mover para pasta</summary>
   <label> Mover para <select value={x.folder_id||""} disabled={blocked} onChange={e=>archive.manage("move",x.id,e.target.value||null)}>
    <option value="">Sem pasta</option>{archive.folders.map(f=><option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
   </details>
 </div>;
 return <div className="bn-archive-menu">
 <button type="button" disabled={blocked} onClick={create}><Plus size={15}/> Nova conversa</button>
 <form className="bn-folder-create" onSubmit={async e=>{e.preventDefault();if(folderName.trim()&&await archive.manage("folder",folderName.trim()))setFolderName("");}}>
 <input aria-label="Nome da nova pasta" maxLength={80} value={folderName} onChange={e=>setFolderName(e.target.value)} placeholder="Nova pasta"/>
 <button type="submit" disabled={blocked||!folderName.trim()}>Criar pasta</button></form>
 <div className="bn-archive-list" aria-label="Conversas salvas">
 {archive.folders.map(f=><div className="bn-folder-row" key={f.id}>
   <details open><summary>📁 {f.name}</summary>{archive.rows.filter(x=>x.folder_id===f.id).map(row)}</details>
   <button type="button" className="bn-folder-delete" title="Excluir pasta sem apagar conversas" aria-label={"Excluir pasta "+f.name} disabled={blocked} onClick={()=>setFolderConfirm(f.id)}>×</button>
   {folderConfirm===f.id&&<div className="bn-delete-confirm"><small>Excluir a pasta? As conversas serão mantidas fora dela.</small><button type="button" disabled={blocked} onClick={async()=>{if(await archive.manage("delete_folder",f.id))setFolderConfirm(null);}}>Excluir pasta</button><button type="button" onClick={()=>setFolderConfirm(null)}>Cancelar</button></div>}
 </div>)}
 {archive.rows.filter(x=>!x.folder_id||!archive.folders.some(f=>f.id===x.folder_id)).map(row)}
 {!archive.rows.some(x=>x.id===archive.id)&&archive.id&&<small>Conversa atual (nova)</small>}
 {!archive.rows.length&&!archive.id&&<small>{archive.busy?"Carregando conversas…":"Nenhuma conversa disponível"}</small>}
 </div>{archive.error&&<small role="alert">{archive.error}</small>}</div>;
}
export function MicControl({voiceOn,toggleVoice,voiceMode,setVoiceMode}){
 return <div className="bn-mic-control"><button type="button" aria-pressed={voiceOn} title={voiceOn?"Desligar microfone":"Ligar microfone"} onClick={toggleVoice} style={{color:voiceOn?"#50be94":"var(--muted)"}}>{voiceOn?<Mic size={17}/>:<MicOff size={17}/>} {voiceOn?"Mic ligado":"Mic desligado"}</button>
 <details><summary aria-label="Modo do microfone"><ChevronDown size={15}/></summary><div className="bn-chat-pop"><label><input type="radio" checked={voiceMode==="auto"} onChange={()=>setVoiceMode("auto")}/> Enviar tudo automaticamente</label><label><input type="radio" checked={voiceMode==="direct"} onChange={()=>setVoiceMode("direct")}/> Direto seletivo · revisar quando incerto</label><label><input type="radio" checked={voiceMode==="review"} onChange={()=>setVoiceMode("review")}/> Perguntar antes de enviar</label><small>O envio automático encaminha sua fala ao chat normal, inclusive pedidos de ação; as verificações do kernel continuam ativas. Use somente quando desejar enviar sua fala.</small></div></details></div>;
}
export function LiveTask({pending,events,stream}){
 if(!pending)return null;
 const last=events?.[events.length-1];
 const label=last?.kind==="model_selected"?"Modelo em inferência":last?.kind==="task_finished"?"Recebendo resultado":last?.kind==="task_started"?"Processando solicitação":last?.state||"Aguardando resposta do kernel";
 return <div className="bn-live-task" role="status"><span className="bn-live-dot"/>{label}{last?.model?" · "+last.model:""}{stream?.gap?" · fluxo parcial":""}</div>;
}
