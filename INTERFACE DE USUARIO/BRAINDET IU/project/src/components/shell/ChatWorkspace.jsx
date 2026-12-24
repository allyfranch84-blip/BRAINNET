
import React,{useState,useEffect,useRef,useCallback} from "react";
import {Mic,MicOff,ChevronDown,Plus} from "lucide-react";

const newId=()=>crypto.randomUUID().replaceAll("-","");
export function chatArea(view){
  if(view==="notes"||view?.startsWith("note-"))return "notes";
  return view==="editor"||view==="vision"?view:"common";
}

export function useChatArchive(kernel,messages,setMessages,pending,executionRef,makeWelcome,area="common"){
  const common=useRef(null),specialists=useRef({});
  const [failedTarget,setFailedTarget]=useState(null);
  const [id,setId]=useState(null),[rows,setRows]=useState([]),[folders,setFolders]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(true);
  const [openIds,setOpenIds]=useState([]);
  const [pair,setPair]=useState([]);
  const drafts=useRef(new Map());
  const mode=useRef("independent");
  const modelChoices=useRef([]);
  function pairWith(other,left){
    if(!ready.current||pending||busy||!id||id===other||
       (!rows.some(row=>row.id===other)&&!openIds.includes(other)))return;
    setOpenIds(old=>old.includes(other)?old:[...old,other]);
    setPair(left?[other,id]:[id,other]);
  }
  const ready=useRef(false), active=useRef(null), queue=useRef(Promise.resolve());
  const isCurrent=useCallback(key=>ready.current&&!!key&&active.current===key,[]);
  const last=useRef(messages);last.current=messages;
  const saved=useRef(null);
  const writes=useRef(0);
  // Keep the normal command lane closed while either text-only request is active.
  const running=useRef(new Map());
  const cancelled=useRef(new Set());
  function cancelPair(key){
    const token=running.current.get(key);
    if(!token)return;
    cancelled.current.add(token);
    setPairErrors(old=>({...old,[key]:"Cancelamento solicitado…"}));
    kernel.call("workspace_pair_cancel",key,token);
  }
  const [jobs,setJobs]=useState({});
  const [pairErrors,setPairErrors]=useState({});
  const [revisions,setRevisions]=useState({});
  async function sendPair(key,draft,mode,models){
    if(!pair.includes(key)||pending||running.current.has(key)||
       (!running.current.size&&(!ready.current||busy||executionRef.current.queue||
       executionRef.current.processing||executionRef.current.stopping)))return;
    const token=newId();
    running.current.set(key,token);
    ready.current=false;setBusy(true);
    setJobs(old=>({...old,[key]:token}));
    setPairErrors(old=>({...old,[key]:""}));
    try{
      await queue.current;
      if(key===active.current&&last.current!==saved.current)await persist(key,last.current);
      if(cancelled.current.has(token))throw Error("Geração cancelada.");
      const result=await kernel.call("workspace_pair_chat",key,token,draft,mode,models);
      if(!result?.ok||result.id!==key||result.request!==token||result.turns?.length!==2)
        throw Error(result?.error||"Não foi possível confirmar a resposta.");
      if(key===active.current){
        const next=[...last.current,...result.turns];
        saved.current=last.current=next;setMessages(next);
      }
      if(drafts.current.get(key)===draft)drafts.current.delete(key);
      setPairErrors(old=>({...old,[key]:""}));
      setRevisions(old=>({...old,[key]:token}));
      try{await refresh();}catch{setError("Resposta salva. Lista de conversas indisponível.");}
    }catch(e){
      setPairErrors(old=>({...old,[key]:String(e.message||e)}));
    }finally{
      cancelled.current.delete(token);
      running.current.delete(key);
      setJobs(old=>({...old,[key]:null}));
      if(!running.current.size){ready.current=true;setBusy(false);}
    }
  }

  useEffect(()=>{
    const warn=e=>{if(running.current.size||writes.current|| (active.current&&saved.current!==last.current)){e.preventDefault();e.returnValue="";}};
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
    specialists.current=r.specialists||{};
    setRows(r.chats);setFolders(r.folders||[]);
    return r.chats;
  },[kernel.call]);
  const activate=useCallback(async(key)=>{
    const r=await kernel.call("workspace_chat_activate",key);
    if(r?.ok!==true)throw Error(r?.error||"Não foi possível abrir a conversa");
    const specialist=Object.values(specialists.current).includes(key);
    if(!specialist){
      common.current=key;
      setPair(old=>old.length&&!old.includes(key)?[]:old);
      setOpenIds(old=>old.includes(key)?old:[...old,key]);
      try{localStorage.setItem("bn_active_chat",key);}catch{}
    }
    active.current=key;setId(key);
    const restored=r.messages.length?r.messages:[makeWelcome()];
    last.current=restored;saved.current=restored;setMessages(restored);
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
  const target=area==="common"?common.current:specialists.current[area];
  const aligned=!!id&&id===target;
  const retry=useCallback(async()=>{
    if(failedTarget){setFailedTarget(null);setError("");return true;}
    if(!ready.current||!active.current)return false;
    try{await persist(active.current,last.current);await refresh();setError("");return true;}
    catch(e){setError(String(e.message||e));return false;}
  },[persist,refresh,failedTarget]);
  const open=useCallback(async key=>{
    if(!ready.current||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping||pending||busy)return false;
    if(key===active.current){
      if(!Object.values(specialists.current).includes(key))setOpenIds(old=>old.includes(key)?old:[...old,key]);
      return true;
    }
    ready.current=false;setBusy(true);
    try{
      if(saved.current!==last.current)await persist(active.current,last.current);
      await activate(key);
      await refresh();setError("");return true;
    }catch(e){setError(String(e.message||e));ready.current=true;return false;}
    finally{setBusy(false);}
  },[persist,activate,refresh,pending,busy,executionRef]);
  // Serialize transitions with the existing writer. If navigation changes while
  // a command is pending, only the latest destination will be activated.
  useEffect(()=>{
    if(!id||busy||pending||!ready.current)return;
    if(aligned){
      if(failedTarget){setFailedTarget(null);setError("");}
      return;
    }
    if(failedTarget===area)return;
    if(!target){
      setFailedTarget(area);setError("Especialista indisponível. Atualize o núcleo da BrainNet.");return;
    }
    open(target).then(ok=>{if(!ok)setFailedTarget(area);});
  },[id,busy,pending,aligned,area,target,failedTarget,open]);
  const manage=useCallback(async(action,...args)=>{
    if(!ready.current||pending||busy||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping)return false;
    ready.current=false;setBusy(true);
    try{
      await persist(active.current,last.current);
      if(action==="delete"&&args[0]===active.current)await activate(newId());
      const result=await kernel.call("workspace_chat_manage",action,...args);
      if(result?.ok!==true)throw Error(result?.error||"Operação indisponível");
      if(action==="fork")await activate(result.id);
      if(action==="delete"){
        drafts.current.delete(args[0]);
        if(common.current===args[0])common.current=newId();
        setPair(old=>old.includes(args[0])?[]:old);
        setOpenIds(old=>old.filter(key=>key!==args[0]));
      }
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
    setPair(old=>old.includes(key)?[]:old);
    setOpenIds(old=>old.filter(x=>x!==key));return true;
  },[openIds,open,persist,pending,busy,executionRef]);
  return {id,area,aligned,commonId:common.current,rows,folders,error,busy:busy||!aligned,ready,isCurrent,pair,setPair,pairWith,drafts,mode,modelChoices,sendPair,cancelPair,jobs,pairErrors,revisions,pairBusy:Object.values(jobs).some(Boolean),append,retry,open,openIds,close,create:()=>open(newId()),manage,
          fork:index=>manage("fork",active.current,index)};
}
const TAB_TYPE="application/x-brainnet-tab";
export function dragConversation(e,id){
  e.dataTransfer.setData(TAB_TYPE,JSON.stringify({kind:"chat",id}));
  e.dataTransfer.effectAllowed="copy";
}

function PreviewChat({id,kernel,archive,blocked,activate,direct=false}){
  const [preview,setPreview]=useState(null);
  const [draft,setDraft]=useState(()=>archive.drafts.current.get(id)||"");
  const scroll=useRef(null);
  useEffect(()=>{
    let live=true;
    kernel.call("workspace_chat_preview",id).then(r=>{
      if(live)setPreview(r?.ok&&r.id===id?r:{error:r?.error||"Conversa indisponível"});
    }).catch(()=>{if(live)setPreview({error:"Falha ao ler a conversa."});});
    return ()=>{live=false;};
  },[id,kernel.call]);
  useEffect(()=>{if(scroll.current)scroll.current.scrollTop=scroll.current.scrollHeight;},[preview]);
  return <div className="bn-chat-glass bn-preview-chat"
    onDragOver={e=>{if(Array.from(e.dataTransfer.types).includes("Files")){e.preventDefault();e.dataTransfer.dropEffect="none";}}}
    onDrop={e=>e.preventDefault()}>
    <div ref={scroll} tabIndex={0} className="bn-preview-history" aria-label="Histórico da segunda conversa">
      {!preview?"Carregando…":preview.error?<p role="alert">{preview.error}</p>:<>
        {preview.count>preview.messages.length&&<small>Últimas 100 mensagens · ative para ler todo o histórico</small>}
        {!preview.count&&<small>Nova conversa</small>}
        {preview.messages.map((m,i)=><article key={i} data-role={m.role}>
          <strong>{m.role==="user"?"Você":"BrainNet"}</strong>
          <div>{m.text}{m.truncated?"…":""}</div>
        </article>)}
      </>}
    </div>
    <form className="bn-chat-composer" onSubmit={e=>{e.preventDefault();if(!blocked&&draft.trim())activate(draft);}}>
      <textarea rows={2} maxLength={direct?4000:undefined}
        aria-label={direct?"Mensagem da conversa "+id:"Mensagem da segunda conversa"}
        onKeyDown={e=>{if(direct&&e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){
          e.preventDefault();if(!blocked&&preview?.messages&&draft.trim())activate(draft);
        }}}
        disabled={direct?!!archive.jobs[id]:archive.busy} value={draft}
        placeholder={direct?"Mensagem · Shift + Enter para nova linha":"Escreva aqui enquanto o outro chat responde…"}
        onChange={e=>{archive.drafts.current.set(id,e.target.value);setDraft(e.target.value);}}/>
      {direct&&archive.jobs[id]?<button type="button" onClick={()=>archive.cancelPair(id)}>Parar</button>:
       <button type="submit" disabled={blocked||!preview?.messages||!draft.trim()}>Enviar</button>}
    </form>
  </div>;
}

function ParallelChats({archive,kernel,pending,mode,setMode}){
  const [catalog,setCatalog]=useState([]);
  const [selection,setSelection]=useState([]);
  const [status,setStatus]=useState("Consultando o Ollama local…");
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    let live=true;
    kernel.call("workspace_pair_models").then(r=>{
      if(!live)return;
      const available=r?.ok&&Array.isArray(r.models)?r.models:[];
      setCatalog(available);
      const retained=archive.modelChoices.current.filter(name=>available.includes(name));
      setSelection([...new Set([...retained,...available])].slice(0,2));
      setStatus(r?.error||(!available.length?"Nenhum modelo local de 0,6B encontrado.":""));
    });
    return ()=>{live=false;};
  },[kernel.call,retry,archive.modelChoices]);
  const shared=mode==="shared";
  const missing=shared?!selection[0]:!selection[1]||selection[0]===selection[1];
  const blocked=pending||archive.busy;
  function choose(index,name){
    const next=[...selection];
    if(next[1-index]===name)next[1-index]=next[index];
    next[index]=name;archive.modelChoices.current=next;setSelection(next);
  }
  return <div className="bn-pair-layout">
    <div className="bn-pair-toolbar">
      <select aria-label="Modo do chat dividido" value={mode} disabled={blocked} onChange={e=>setMode(e.target.value)}>
        <option value="independent">Independentes</option>
        <option value="cooperative">Cooperativos</option>
        <option value="shared">Compartilhado</option>
      </select>
      {(shared?[0]:[0,1]).map(i=><select key={i} aria-label={shared?"Modelo compartilhado":i?"Modelo da direita":"Modelo da esquerda"}
          disabled={blocked||!catalog.length} value={selection[i]||""} onChange={e=>choose(i,e.target.value)}>
          {!selection[i]&&<option value="">Falta um modelo</option>}
          {catalog.map(name=><option key={name} value={name}>{name}</option>)}
        </select>)}
        <button disabled={blocked} onClick={()=>setRetry(x=>x+1)}>Atualizar</button>
      <button disabled={blocked} onClick={()=>setMode("tools")}>Ferramentas</button>
      <button disabled={blocked} onClick={()=>archive.setPair([])}>Encerrar divisão</button>
    </div>
    <small role="status">{status||(missing?"Instale dois modelos distintos de 0,6B ou escolha Compartilhado.":mode==="cooperative"?
      "Cada lado escreve com seu modelo e usa o outro para revisar. Os históricos continuam separados.":
      shared?"Um modelo atende as duas conversas com históricos separados.":"Um modelo por conversa. Use Ferramentas para comandos e ações.")}</small>
    <div className="bn-chat-pair" data-split="true">
      {archive.pair.map((id,i)=>{
        const models=shared?[selection[0]]:[selection[i],selection[1-i]];
        const title=archive.rows.find(r=>r.id===id)?.title||"Nova conversa";
        return <section className="bn-chat-column" key={id}>
          <header><strong title={title}>{title}</strong><small>{archive.jobs[id]?"Gerando…":i?"Direita":"Esquerda"}</small></header>
          {archive.pairErrors[id]&&<small role="alert">{archive.pairErrors[id]}</small>}
          <PreviewChat key={archive.revisions[id]||id} id={id} archive={archive} kernel={kernel}
            direct blocked={missing||pending||!!archive.jobs[id]||(archive.busy&&!archive.pairBusy)}
            activate={draft=>archive.sendPair(id,draft,mode,models)}/>
        </section>;
      })}
    </div>
  </div>;
}

export function ChatPair({archive,pending,kernel,children}){
  const [mode,changeMode]=useState(()=>archive.mode.current);
  const setMode=value=>{archive.mode.current=value;changeMode(value);};
  const [highlight,setHighlight]=useState(false);
  const [request,setRequest]=useState(null);
  useEffect(()=>{
    if(!highlight)return;
    const reset=()=>setHighlight(false);
    window.addEventListener("dragend",reset);
    return ()=>window.removeEventListener("dragend",reset);
  },[highlight]);
  const blocked=pending||archive.busy||!archive.id;
  const pair=archive.pair;
  const split=pair.length===2&&pair.includes(archive.id)&&pair.every(id=>archive.openIds.includes(id));
  const isTab=e=>Array.from(e.dataTransfer.types).includes(TAB_TYPE);
  function over(e){
    if(!isTab(e))return;
    e.stopPropagation();e.preventDefault();
    e.dataTransfer.dropEffect=blocked?"none":"copy";
    if(!blocked)setHighlight(true);
  }
  function drop(e){
    if(!isTab(e))return;
    e.preventDefault();e.stopPropagation();setHighlight(false);
    if(blocked)return;
    let item;
    try{item=JSON.parse(e.dataTransfer.getData(TAB_TYPE));}catch{return;}
    if(item?.kind!=="chat")return;
    const box=e.currentTarget.getBoundingClientRect();
    archive.pairWith(item.id,e.clientX<box.left+box.width/2);
  }
  if(split&&mode!=="tools")return <ParallelChats archive={archive} kernel={kernel} pending={pending} mode={mode} setMode={setMode}/>;
  return <div className="bn-chat-pair" data-split={split} onDragOverCapture={over} onDropCapture={drop}
    onDragLeave={e=>{if(!e.currentTarget.contains(e.relatedTarget))setHighlight(false);}}>
    {highlight&&<div className="bn-pair-drop"><span>Soltar à esquerda</span><span>Soltar à direita</span></div>}
    {(split?pair:[archive.id]).map(id=>{
      const active=id===archive.id;
      const title=archive.rows.find(row=>row.id===id)?.title||"Nova conversa";
      async function activate(draft){
        if(blocked||active)return;
        if(await archive.open(id)&&draft)setRequest({id,draft});
      }
      return <section key={id||"loading"} className="bn-chat-column" data-current={active}>
        {split&&<header>
          <strong title={title}>{title}</strong>
          {active?<button disabled={blocked} onClick={()=>setMode("independent")}>Modelos paralelos</button>:<button disabled={blocked} onClick={()=>activate()}>Ativar</button>}
          {!active&&<button aria-label="Encerrar divisão" title="Encerrar divisão" onClick={()=>archive.setPair([])}>×</button>}
        </header>}
        {active?children(request,()=>setRequest(null)): <PreviewChat id={id} kernel={kernel} archive={archive} blocked={blocked} activate={activate}/>}
      </section>;
    })}
  </div>;
}

export function ChatArchiveMenu({archive,pending,onNavigate}){
 const [folderName,setFolderName]=useState(""),[confirm,setConfirm]=useState(null),[folderConfirm,setFolderConfirm]=useState(null);
 const blocked=pending||archive.busy||!archive.id;
 const choose=async key=>{if(await archive.open(key))onNavigate?.();};
 const create=async()=>{if(await archive.create())onNavigate?.();};
 const remove=async key=>{if(await archive.manage("delete",key))setConfirm(null);};
 const row=x=><div key={x.id} className="bn-chat-archive-row">
   <div className="bn-archive-line"><button type="button" className="bn-archive-title" draggable={!blocked} onDragStart={e=>dragConversation(e,x.id)} title={x.title+" · arraste sobre outra conversa para dividir ou para a barra de abas"} aria-current={x.id===archive.id?"true":undefined} disabled={blocked} onClick={()=>choose(x.id)}>{x.parent_id?"↳ ":""}{x.title}</button>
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
 {archive.area==="common"&&!archive.rows.some(x=>x.id===archive.id)&&archive.id&&<small>Conversa atual (nova)</small>}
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
