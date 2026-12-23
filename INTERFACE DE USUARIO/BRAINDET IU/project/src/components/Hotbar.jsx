import React,{useEffect,useRef,useState} from "react";
import {Mic,MicOff,MessageCircle,Maximize2,ChevronRight,X,Send,BrainCircuit} from "lucide-react";

function Control({label,icon:Icon,active=false,onClick,disabled=false}) {
  return <button type="button" className="bn-hotbar-button" aria-label={label} title={label}
    aria-pressed={active} disabled={disabled||typeof onClick!=="function"} onClick={onClick}>
    <Icon size={20} strokeWidth={1.7}/>
  </button>;
}

export default function Hotbar({isMicActive=false,onMic,onSearch,onExpand,onClose,
  open=false,onToggleChat,messages=[],onSend,pending=false,error="",ready=true}) {
  const [draft,setDraft]=useState("");
  const input=useRef(null),log=useRef(null);
  useEffect(()=>{if(open)input.current?.focus();},[open]);
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight;},[messages,pending,open]);
  const send=async()=>{
    const text=draft.trim();
    if(!text||pending||!ready||typeof onSend!=="function")return;
    const accepted=await onSend(text);
    if(accepted)setDraft(current=>current===draft?"":current);
  };
  return <main className={"bn-hotbar-root"+(open?" bn-hotbar-open":"")} aria-label="Hotbar BrainNet">
    {open&&<section className="bn-hotbar-chat" aria-label="Chat flutuante" aria-live="off">
      <header className="bn-hotbar-header"><BrainCircuit size={20}/><div><strong>BRAINNET</strong><small>Conversa atual · local</small></div>
        <button type="button" aria-label="Recolher chat" title="Recolher chat" onClick={onToggleChat}><ChevronRight size={20}/></button>
      </header>
      <div ref={log} className="bn-hotbar-log" role="log" aria-live="polite">
        {!messages.length&&<p className="bn-hotbar-empty">Como posso ajudar?</p>}
        {messages.map(m=><article key={m.id} className={"bn-hotbar-message "+(m.role==="user"?"bn-hotbar-user":"bn-hotbar-ai")}>
          <small>{m.role==="user"?"Você":"BrainNet"}</small><div>{m.text}</div>
        </article>)}
        {pending&&<span className="bn-hotbar-pending" role="status"><i/> Processando…</span>}
      </div>
      {error&&<small role="alert" className="bn-hotbar-error">{error}</small>}
      <form className="bn-hotbar-composer" onSubmit={e=>{e.preventDefault();send();}}>
        <textarea ref={input} rows={2} maxLength={4000} aria-label="Digite no chat flutuante" placeholder="Pergunte à BrainNet…"
          value={draft} onChange={e=>setDraft(e.target.value)}
          onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send();}}}/>
        <button type="submit" aria-label="Enviar mensagem" title="Enviar" disabled={!ready||pending||!draft.trim()}><Send size={19}/></button>
      </form>
    </section>}
    <nav className="bn-hotbar-rail" aria-label="Ferramentas da hotbar">
      <span className="bn-hotbar-mark" aria-label="BrainNet"><BrainCircuit size={23} strokeWidth={1.55}/></span>
      <Control label={open?"Recolher chat":"Abrir chat flutuante"} icon={MessageCircle} active={open} onClick={onToggleChat||onSearch} disabled={!ready}/>
      <Control label={isMicActive?"Desligar microfone":"Ligar microfone"} icon={isMicActive?Mic:MicOff} active={isMicActive} onClick={onMic} disabled={!ready}/>
      <Control label="Restaurar interface" icon={Maximize2} onClick={onExpand}/>
      <Control label="Fechar hotbar" icon={X} onClick={onClose}/>
    </nav>
  </main>;
}

// A second native WebView, not a second MasterShell or Kernel. Only the
// narrow API of the existing hotbar session is accessible here.
export function FloatingHotbar(){
  const [ready,setReady]=useState(false),[open,setOpen]=useState(false),[pending,setPending]=useState(false);
  const [messages,setMessages]=useState([]),[error,setError]=useState(""),[mic,setMic]=useState(false);
  const live=useRef(true),busy=useRef(false),seen=useRef(null),request=useRef(null);
  const api=()=>window.pywebview?.api;
  useEffect(()=>{
    live.current=true;let stopped=false,attempts=0,timer=null;
    const activate=async()=>{
      if(stopped||attempts++>=50)return;
      try{
        const r=await api()?.ready();
        if(r?.ok){if(!stopped){setReady(true);setMic(r.voice_active===true);setError("");}return;}
      }catch{}
      if(!stopped)timer=setTimeout(activate,200);
    };
    activate();return()=>{live.current=false;stopped=true;clearTimeout(timer);};
  },[]);
  const resize=async(expanded)=>{
    try{const r=await api()?.set_chat(expanded);if(r?.ok){setOpen(expanded);setError("");return;}setError(r?.error||"Janela indisponível.");}
    catch{setError("Janela indisponível.");}
  };
  useEffect(()=>{
    const key=e=>{if(e.key==="Escape"&&open){e.preventDefault();resize(false);}};
    window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key);
  },[open]);
  useEffect(()=>{
    if(!pending)return;
    let running=false;
    const tick=async()=>{
      if(running||!live.current)return;running=true;
      try{
        const r=await api()?.status();
        const data=r?.result;
        if(data?.id===request.current&&data.id!==seen.current){
          seen.current=data.id;
          if(live.current){setMessages(old=>[...old,{id:data.id+":ai",role:"ai",text:data.reply}].slice(-80));setPending(false);}
          busy.current=false;request.current=null;
        }else if(r?.ok===false&&live.current){setError(r.error||"Hotbar indisponível.");}
      }catch{}finally{running=false;}
    };
    tick();const timer=setInterval(tick,350);return()=>clearInterval(timer);
  },[pending]);
  const submit=async text=>{
    if(busy.current||!ready)return false;
    busy.current=true;setError("");
    try{
      const r=await api()?.send(text);
      if(!r?.ok){setError(r?.error||"Conversa indisponível.");busy.current=false;return false;}
      request.current=r.id;setMessages(old=>[...old,{id:r.id+":user",role:"user",text}].slice(-80));setPending(true);return true;
    }catch{busy.current=false;setError("Conversa indisponível.");return false;}
  };
  const microphone=async()=>{
    try{const r=await api()?.microphone();if(r?.ok)setMic(r.active===true);else setError(r?.error||"Microfone indisponível.");}
    catch{setError("Microfone indisponível.");}
  };
  const restore=()=>api()?.restore();
  return <Hotbar ready={ready} open={open} onToggleChat={()=>resize(!open)} messages={messages}
     onSend={submit} pending={pending} error={error} isMicActive={mic} onMic={microphone} onExpand={restore} onClose={restore}/>;
}
