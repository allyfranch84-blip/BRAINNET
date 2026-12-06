import React,{useState,useRef,useEffect,useMemo} from "react";
import {logBlocks,sourceLink} from "./editorWorkspace.mjs";
// Text transcript, not an xterm/VT screen. Strip escape sequences rather than
// treating shell output as HTML or model instructions.
const clean=s=>s.replace(/\x1b\][^\x07]*(?:\x07|\x1b\\)/g,"").replace(/\x1b\[[0-?]*[ -/]*[@-~]/g,"").replace(/\x1b[()][A-Z0-9]/g,"").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"");
export default function EditorTerminal({kernel,onRefresh,root="",onJump,initialSession=null,visible=true,onStatus}){
 const [command,setCommand]=useState(""),[output,setOutput]=useState(""),[state,setState]=useState(()=>initialSession?{...initialSession,running:true}:null),[error,setError]=useState(""),[opening,setOpening]=useState(false);
 const [structured,setStructured]=useState(false),[filtersOpen,setFiltersOpen]=useState(false),[level,setLevel]=useState("all"),[search,setSearch]=useState(""),[pins,setPins]=useState([]),[follow,setFollow]=useState(true);
 const blocks=useMemo(()=>logBlocks(output),[output]);
 const filtered=useMemo(()=>blocks.filter(b=>(level==="all"||b.level===level)&&b.raw.toLowerCase().includes(search.toLowerCase())),[blocks,level,search]);
 const session=useRef(initialSession?.session??null),cursor=useRef(0),out=useRef(null),history=useRef([]),index=useRef(0),mounted=useRef(true),busy=useRef(false);
 const bridge=useRef(kernel.call),cleanup=useRef(null);bridge.current=kernel.call;
 useEffect(()=>{mounted.current=true;if(cleanup.current!==null){clearTimeout(cleanup.current);cleanup.current=null;}return()=>{mounted.current=false;
  // StrictMode immediately re-runs setup; only close after a real unmount.
  cleanup.current=setTimeout(()=>{if(mounted.current)return;const id=session.current;session.current=null;if(id)Promise.resolve(bridge.current("editor_powershell","close",{session:id})).catch(()=>{});},0);
 };},[]);
 useEffect(()=>{if(follow&&out.current&&visible)out.current.scrollTop=out.current.scrollHeight;},[output,follow,visible]);
 useEffect(()=>{onStatus?.(state?.running?"ativo":state?"encerrado":"sem sessão");},[state?.running,state?.session]);
 useEffect(()=>{
  if(!state?.session)return;
  let live=true,pending=false;
  const poll=async()=>{if(pending||!live)return;pending=true;try{
   const r=await bridge.current("editor_powershell","poll",{session:state.session,cursor:cursor.current});
   if(!live||session.current!==state.session)return;
   if(!r?.ok){setError(r?.error||"Terminal indisponível");return;}
   cursor.current=r.cursor;
   if(r.output||r.truncated)setOutput(old=>(old+(r.truncated?"\n[Saída anterior descartada]\n":"")+clean(r.output||"")).slice(-150000));
   if(!r.running){setState(old=>old?{...old,running:false}:null);}
  }catch{if(live)setError("Falha na ponte do terminal");}finally{pending=false;}};
  poll();const timer=setInterval(poll,visible?250:2000);return()=>{live=false;clearInterval(timer);};
 },[state?.session,visible]);
 async function start(){
  if(busy.current)return;busy.current=true;setOpening(true);setError("");
  try{const r=await bridge.current("editor_powershell","open",{});
   if(!r?.ok)throw Error(r?.error||"PowerShell indisponível");
   if(!mounted.current){await bridge.current("editor_powershell","close",{session:r.session});return;}
   session.current=r.session;cursor.current=0;setOutput("");setPins([]);setState({...r,running:true});
  }catch(e){if(mounted.current)setError(String(e.message||e));}finally{busy.current=false;if(mounted.current)setOpening(false);}
 }
 async function close(){
  const id=session.current;if(!id)return;session.current=null;
  await bridge.current("editor_powershell","close",{session:id});setState(null);
 }
 async function write(text){
  const id=session.current;if(!id)return;
  try{const r=await bridge.current("editor_powershell","write",{session:id,text});if(!r?.ok)throw Error(r?.error||"Entrada recusada");setError("");}
  catch(e){setError(String(e.message||e));}
 }
 function submit(e){
  e.preventDefault();if(!e.nativeEvent?.isTrusted||!state?.running)return;
  const cmd=command;setCommand("");
  if(cmd.trim()){history.current.push(cmd);history.current=history.current.slice(-100);}
  index.current=history.current.length;
  if(state.mode==="PIPE")setOutput(old=>(old+"\n> "+cmd+"\n").slice(-150000));
  write(cmd+"\r");
 }
 function keys(e){
  if(e.key==="ArrowUp"||e.key==="ArrowDown"){e.preventDefault();index.current=Math.max(0,Math.min(history.current.length,index.current+(e.key==="ArrowUp"?-1:1)));setCommand(history.current[index.current]||"");}
  if(e.ctrlKey&&e.key.toLowerCase()==="c"&&!window.getSelection()?.toString()&&state?.mode==="CONPTY"){e.preventDefault();write("\x03");}
 }
 function pin(b){setPins(old=>old.some(x=>x.raw===b.raw)?old.filter(x=>x.raw!==b.raw):[...old.slice(-19),b]);}
 function entry(b,i){const link=sourceLink(b.raw,root);const text=<span style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",color:b.level==="error"?"#f48771":b.level==="warn"?"#dcdcaa":b.level==="info"?"#9cdcfe":undefined}}>{b.kind==="json"?JSON.stringify(b.parsed,null,2):b.raw||" "}</span>;return <div key={b.id+":"+i} style={{display:"flex",gap:6,alignItems:"start",borderBottom:"1px solid #ffffff08"}}><button type="button" title="Fixar ou desafixar mensagem" aria-label="Fixar ou desafixar mensagem" onClick={()=>pin(b)} style={{flexShrink:0,opacity:pins.some(x=>x.raw===b.raw)?1:.55}}>📌</button><div style={{minWidth:0,flex:1}}>{b.kind==="line"?text:<details><summary style={{cursor:"pointer"}}>{b.kind==="json"?"JSON":"Pilha de erro"} · {b.raw.split("\n").length} linha(s) · {b.raw.split("\n")[0].slice(0,100)}</summary>{text}</details>}{link&&onJump&&<button type="button" onClick={()=>onJump(link.path,link.line)} title={link.path}>Ir à linha {link.line} ↗</button>}</div></div>;}
 return <section className="bn-ed-powershell" aria-label="PowerShell integrado" style={{flex:1,minWidth:0,minHeight:0,background:"#11151c",color:"#dbe6ef",border:"1px solid var(--edge)",display:"flex",flexDirection:"column",padding:8,fontFamily:"monospace",fontSize:12}}>
 <header style={{display:"flex",gap:8,alignItems:"center",flexWrap:"wrap"}}><strong>TERMINAL · PowerShell</strong><small>{state?.mode==="CONPTY"?"ConPTY":state?"Sessão persistente · pipes":"Sessão local manual"}</small><span style={{flex:1}}/><button type="button" aria-expanded={filtersOpen} onClick={()=>setFiltersOpen(x=>!x)}>Filtros</button>
 {!state?<button type="button" disabled={opening||kernel.bridge!=="pywebview"} onClick={e=>{if(e.nativeEvent.isTrusted)start();}}>Iniciar PowerShell</button>:<><button type="button" onClick={()=>setOutput("")}>Limpar saída</button><button type="button" onClick={onRefresh}>Atualizar arquivos</button><button type="button" disabled={!state.running||state.mode!=="CONPTY"} onClick={e=>{if(e.nativeEvent.isTrusted)write("\x03");}}>Ctrl+C</button><button type="button" onClick={close}>Encerrar</button></>}
 </header>
 {state&&<small style={{overflowWrap:"anywhere"}}>Raiz inicial: {state.root}{!state.running?" · sessão encerrada":""}</small>}
 {state?.mode==="PIPE"&&<small>PowerShell real; aplicativos de tela cheia e Ctrl+C requerem pseudoterminal.</small>}
 {error&&<small role="alert">{error}</small>}
 <div className="bn-ed-terminal-filters" hidden={!filtersOpen}><button type="button" onClick={()=>setStructured(x=>!x)}>{structured?"Texto bruto":"Logs estruturados"}</button><select aria-label="Filtrar nível de log" value={level} onChange={e=>{setLevel(e.target.value);setStructured(true);}}><option value="all">Todos</option><option value="error">Erros</option><option value="warn">Avisos</option><option value="info">Informações</option><option value="other">Outros</option></select><input aria-label="Buscar logs" placeholder="Buscar logs..." value={search} onChange={e=>{setSearch(e.target.value);setStructured(true);}} style={{width:120,background:"#1c2730",color:"inherit"}}/><label><input type="checkbox" checked={follow} onChange={e=>setFollow(e.target.checked)}/> Seguir saída</label></div>{structured&&pins.length>0&&<details open style={{maxHeight:85,overflow:"auto",borderBottom:"1px solid #34404b"}}><summary>Fixadas ({pins.length})</summary>{pins.map(entry)}</details>}<div ref={out} aria-label="Saída do PowerShell" onScroll={()=>{const el=out.current;if(el&&el.scrollHeight-el.scrollTop-el.clientHeight>35&&follow)setFollow(false);}} style={{flex:1,minHeight:0,overflowY:"auto",whiteSpace:"pre-wrap",overflowWrap:"anywhere",userSelect:"text",margin:"6px 0"}}>{!output?(!state?"Abra um terminal para começar.":""):structured?<>{filtered.length>500&&<small>Mostrando últimas 500 mensagens correspondentes. Use busca ou texto bruto.</small>}{filtered.slice(-500).map(entry)}</>:output}</div>
 <form onSubmit={submit} style={{display:"flex",gap:6}}><span>PS&gt;</span><input aria-label="Comando PowerShell" autoComplete="off" spellCheck={false} disabled={!state?.running} value={command} onChange={e=>setCommand(e.target.value)} onKeyDown={keys} style={{flex:1,minWidth:0,background:"transparent",color:"inherit",outline:"none"}} placeholder="Get-Location, cd, git status, cargo build ..."/><button disabled={!state?.running}>Executar</button></form></section>;
}
