import React, { useEffect, useRef, useState } from "react";
import {chatSearchTarget} from "./shell/browserNavigation.mjs";

const actionStyle = { color: "var(--cyan)", border: "1px solid var(--edge)", background: "var(--chip)" };

export function useChatInputFocus(messages, pending, enabled = true) {
  const inputRef = useRef(null);
  useEffect(() => {
    if (pending || !enabled) return undefined;
    const timer = setTimeout(() => {
      if (!document.hasFocus() || document.querySelector('[aria-modal="true"]') || Date.now() < (window.__brainnetNoFocusUntil || 0)) return;
      inputRef.current?.focus({ preventScroll: true });
    }, 0);
    return () => clearTimeout(timer);
  }, [messages, pending, enabled]);
  return inputRef;
}

export function ActionIcon({name}){
 const paths={copy:<><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></>,volume:<><path d="M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6M18 6a8 8 0 0 1 0 12"/></>,search:<><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></>,branch:<><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M6 7v10M18 7v2a6 6 0 0 1-6 6H6"/></>,down:<path d="M12 4v15m-6-6 6 6 6-6"/>};
 return <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}
export function CopyButton({ text, label = "Copiar", iconOnly=false }) {
  const [status, setStatus] = useState("");
  const copy = async () => {
    try {
      if (window.pywebview?.api?.copy_text) {
        const result = await window.pywebview.api.copy_text(text);
        if (!result?.ok) throw new Error(result?.log || "Não foi possível copiar.");
      } else {
        await navigator.clipboard.writeText(text);
      }
      setStatus("Copiado");
    } catch (error) { setStatus(error?.message || "Falha ao copiar"); }
  };
  return <span><button type="button" aria-label={label} title={label} className={iconOnly?"bn-message-action":"rounded-full px-3 py-1 text-xs"} style={iconOnly?undefined:actionStyle} onClick={copy}>{iconOnly?<ActionIcon name="copy"/>:label}</button>{status && <span role="status" className="ml-2 text-xs">{status}</span>}</span>;
}

export function MessageActions({ text, onSend, pending, onFork, forkDisabled }) {
  return <div className="bn-message-actions" role="group" aria-label="Ações da resposta">
    <CopyButton text={text} iconOnly />
    <button type="button" aria-label="Ler tudo" title="Ler tudo" className="bn-message-action" disabled={pending} onClick={() => onSend(`/leia ${text}`)}><ActionIcon name="volume"/></button>
    <button type="button" aria-label="Pesquisar resposta" title="Pesquisar resposta" className="bn-message-action" disabled={pending} onClick={() => onSend(`/pesquise ${text}`)}><ActionIcon name="search"/></button>
    {onFork&&<button type="button" aria-label="Ramificar daqui" title="Ramificar daqui" className="bn-message-action" disabled={forkDisabled} onClick={onFork}><ActionIcon name="branch"/></button>}
  </div>;
}

export function SearchButton({ draft, openBrowserTab, onOpened, pending }) {
  const [error,setError]=useState("");
  const search=()=>{try{if(!openBrowserTab(chatSearchTarget(draft)))throw Error("Limite de três abas web. Feche uma para pesquisar.");setError("");onOpened?.();}catch(e){setError(e.message||"Pesquisa não aberta.");}};
  return <span className="relative shrink-0"><button type="button" aria-label="Pesquisar no navegador interno" title="Pesquisar em nova aba do navegador interno" disabled={pending} className="grid h-10 w-10 place-items-center rounded-full" style={actionStyle} onClick={search}><ActionIcon name="search"/></button>{error&&<span role="alert" style={{position:"absolute",bottom:"100%",right:0,width:220,zIndex:20,padding:8,background:"var(--surface,#20232c)",color:"var(--text)",border:"1px solid var(--edge)",borderRadius:8}}>{error}</span>}</span>;
}
