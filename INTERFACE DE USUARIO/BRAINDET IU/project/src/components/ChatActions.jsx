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

export function CopyButton({ text, label = "📋 Copiar" }) {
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
  return <span><button type="button" className="rounded-full px-3 py-1 text-xs" style={actionStyle} onClick={copy}>{label}</button>{status && <span role="status" className="ml-2 text-xs">{status}</span>}</span>;
}

export function MessageActions({ text, onSend, pending }) {
  return <div className="mt-2 flex flex-wrap gap-2" aria-label="Ações da resposta">
    <CopyButton text={text} />
    <button type="button" title="Ler tudo" className="rounded-full px-3 py-1 text-xs" style={actionStyle} disabled={pending} onClick={() => onSend(`/leia ${text}`)}>🔊 Ler Tudo</button>
    <button type="button" title="Pesquisar resposta" className="rounded-full px-3 py-1 text-xs" style={actionStyle} disabled={pending} onClick={() => onSend(`/pesquise ${text}`)}>🔍 Pesquisar</button>
  </div>;
}

export function SearchButton({ draft, openBrowserTab, onOpened, pending }) {
  const [error,setError]=useState("");
  const search=()=>{try{if(!openBrowserTab(chatSearchTarget(draft)))throw Error("Limite de três abas web. Feche uma para pesquisar.");setError("");onOpened?.();}catch(e){setError(e.message||"Pesquisa não aberta.");}};
  return <span className="relative shrink-0"><button type="button" aria-label="Pesquisar no navegador interno" title="Pesquisar em nova aba do navegador interno" disabled={pending} className="grid h-10 w-10 place-items-center rounded-full" style={actionStyle} onClick={search}>🔍</button>{error&&<span role="alert" style={{position:"absolute",bottom:"100%",right:0,width:220,zIndex:20,padding:8,background:"var(--surface,#20232c)",color:"var(--text)",border:"1px solid var(--edge)",borderRadius:8}}>{error}</span>}</span>;
}
