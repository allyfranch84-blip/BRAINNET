import React,{useState,useRef,useEffect} from "react";
// Text transcript, not an xterm/VT screen. Strip escape sequences rather than
// treating shell output as HTML or model instructions.
const clean=s=>s.replace(/\x1b\][^\x07]*(?:\x07|\x1b\\)/g,"").replace(/\x1b\[[0-?]*[ -/]*[@-~]/g,"").replace(/\x1b[()][A-Z0-9]/g,"").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"");
export default function EditorTerminal({kernel,onRefresh}){
 const [command,setCommand]=useState(""),[output,setOutput]=useState(""),[state,setState]=useState(null),[error,setError]=useState(""),[opening,setOpening]=useState(false);
 const session=useRef(null),cursor=useRef(0),out=useRef(null),history=useRef([]),index=useRef(0),mounted=useRef(true),busy=useRef(false);
 const bridge=useRef(kernel.call);bridge.current=kernel.call;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;const id=session.current;session.current=null;if(id)bridge.current("editor_powershell","close",{session:id});};},[]);
 useEffect(()=>{if(out.current)out.current.scrollTop=out.current.scrollHeight;},[output]);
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
  poll();const timer=setInterval(poll,250);return()=>{live=false;clearInterval(timer);};
 },[state?.session]);
 async function start(){
  if(busy.current)return;busy.current=true;setOpening(true);setError("");
  try{const r=await bridge.current("editor_powershell","open",{});
   if(!r?.ok)throw Error(r?.error||"PowerShell indisponível");
   if(!mounted.current){await bridge.current("editor_powershell","close",{session:r.session});return;}
   session.current=r.session;cursor.current=0;setOutput("");setState({...r,running:true});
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
 return <section aria-label="PowerShell integrado" style={{flex:1,minWidth:0,minHeight:0,background:"#11151c",color:"#dbe6ef",border:"1px solid var(--edge)",display:"flex",flexDirection:"column",padding:8,fontFamily:"monospace",fontSize:12}}>
 <header style={{display:"flex",gap:8,alignItems:"center",flexWrap:"wrap"}}><strong>TERMINAL · PowerShell</strong><small>{state?.mode==="CONPTY"?"ConPTY":state?"Sessão persistente · pipes":"Sessão local manual"}</small><span style={{flex:1}}/>
 {!state?<button type="button" disabled={opening||kernel.bridge!=="pywebview"} onClick={e=>{if(e.nativeEvent.isTrusted)start();}}>Novo terminal +</button>:<><button type="button" onClick={()=>setOutput("")}>Limpar saída</button><button type="button" onClick={onRefresh}>Atualizar arquivos</button><button type="button" disabled={!state.running||state.mode!=="CONPTY"} onClick={e=>{if(e.nativeEvent.isTrusted)write("\x03");}}>Ctrl+C</button><button type="button" onClick={close}>Encerrar</button></>}
 </header>
 {state&&<small style={{overflowWrap:"anywhere"}}>Raiz inicial: {state.root}{!state.running?" · sessão encerrada":""}</small>}
 {state?.mode==="PIPE"&&<small>PowerShell real; aplicativos de tela cheia e Ctrl+C requerem pseudoterminal.</small>}
 {error&&<small role="alert">{error}</small>}
 <pre ref={out} aria-label="Saída do PowerShell" style={{flex:1,overflowY:"auto",whiteSpace:"pre-wrap",overflowWrap:"anywhere",userSelect:"text",margin:"6px 0"}}>{output||(!state?"Abra um terminal para começar.":"")}</pre>
 <form onSubmit={submit} style={{display:"flex",gap:6}}><span>PS&gt;</span><input aria-label="Comando PowerShell" autoComplete="off" spellCheck={false} disabled={!state?.running} value={command} onChange={e=>setCommand(e.target.value)} onKeyDown={keys} style={{flex:1,minWidth:0,background:"transparent",color:"inherit",outline:"none"}} placeholder="Get-Location, cd, git status, cargo build ..."/><button disabled={!state?.running}>Executar</button></form></section>;
}
