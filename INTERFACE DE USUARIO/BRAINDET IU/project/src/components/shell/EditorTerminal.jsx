import React,{useState,useRef,useEffect} from "react";
export default function EditorTerminal({kernel,disabled,onBuilt}){
 const [command,setCommand]=useState(""),[lines,setLines]=useState(["Terminal de desenvolvimento local · digite help para listar comandos."]),[busy,setBusy]=useState(false);
 const out=useRef(null),lock=useRef(false);
 useEffect(()=>{if(out.current)out.current.scrollTop=out.current.scrollHeight;},[lines,busy]);
 const run=async e=>{
  e.preventDefault();const cmd=command.trim();if(!cmd||lock.current||disabled)return;
  setCommand("");if(cmd==="clear"){setLines([]);return;}
  lock.current=true;setBusy(true);
  setLines(old=>[...old.slice(-39),"> "+cmd]);
  try{const r=await kernel.call("code_editor","terminal",{command:cmd});
   setLines(old=>[...old.slice(-39),r?.ok?(r.output||"")+ "\n["+r.status+" · saída "+(r.exit_code??"—")+(r.truncated?" · truncado":"")+"]":r?.error||"Terminal indisponível"]);
   if(cmd==="cargo build"&&r?.exit_code===0)onBuilt?.();
  }catch{setLines(old=>[...old.slice(-39),"Falha na ponte local."]);}
  finally{lock.current=false;setBusy(false);}
 };
 return <section aria-label="Terminal integrado" style={{flex:"0 0 25%",minHeight:135,maxHeight:240,background:"#11151c",color:"#dbe6ef",border:"1px solid var(--edge)",display:"flex",flexDirection:"column",padding:8,fontFamily:"monospace",fontSize:12}}>
 <header>TERMINAL · BRAINNET <small> | tarefas locais permitidas</small></header>
 <pre ref={out} aria-live="polite" style={{flex:1,overflowY:"auto",whiteSpace:"pre-wrap",overflowWrap:"anywhere",userSelect:"text",margin:"6px 0"}}>{lines.join("\n")}{busy?"\nExecutando...":""}</pre>
 <form onSubmit={run} style={{display:"flex",gap:6}}><span>PS&gt;</span><input aria-label="Comando do terminal" autoComplete="off" spellCheck={false} disabled={disabled||busy} value={command} onChange={e=>setCommand(e.target.value)} style={{flex:1,minWidth:0,background:"transparent",color:"inherit",outline:"none"}} placeholder="help, git status, cargo build, cargo test"/><button disabled={disabled||busy||!command.trim()}>Executar</button></form></section>;
}
