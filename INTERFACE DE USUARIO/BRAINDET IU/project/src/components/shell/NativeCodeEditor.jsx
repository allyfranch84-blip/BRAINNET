import React,{useState,useRef,useEffect,useCallback} from "react";
import EditorTerminal from "./EditorTerminal.jsx";
import ProjectExplorer from "./ProjectExplorer.jsx";
import EditorDocumentPane from "./EditorDocumentPane.jsx";
import {ResizeHandle,SplitStrip} from "./EditorSplitStrip.jsx";
import "./nativeEditor.css";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
export default function NativeCodeEditor({kernel,onClose}){
 const [entries,setEntries]=useState([]),[root,setRoot]=useState(""),[revision,setRevision]=useState(0),[filter,setFilter]=useState("");
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [agentDraft,setAgentDraft]=useState(null),[agentFile,setAgentFile]=useState(0),[createdFiles,setCreatedFiles]=useState([]),[proposalOpen,setProposalOpen]=useState(false);
 const [panes,setPanes]=useState([1]),[active,setActive]=useState(1),[codeAxis,setCodeAxis]=useState("x"),[panePaths,setPanePaths]=useState({});
 const [terminals,setTerminals]=useState([1]),[terminalOpen,setTerminalOpen]=useState(false),[terminalAxis,setTerminalAxis]=useState("x");
 const [explorerOpen,setExplorerOpen]=useState(true),[chatOpen,setChatOpen]=useState(true),[chatHost,setChatHost]=useState(null);
 const [explorerWidth,setExplorerWidth]=useState(19),[chatWidth,setChatWidth]=useState(30),[terminalHeight,setTerminalHeight]=useState(30);
 const rootRef=useRef(null),workspaceRef=useRef(null),filterRef=useRef(null),paneRefs=useRef({}),locked=useRef(false),nextPane=useRef(2),nextTerminal=useRef(2);
 const onPathChange=useCallback((id,path)=>setPanePaths(old=>old[id]===path?old:{...old,[id]:path}),[]);
 async function call(op,args={},apply=()=>{}){
  if(locked.current)return;locked.current=true;setBusy(true);setError("");
  try{const r=await kernel.call("code_editor",op,args);if(!r?.ok)throw Error(r?.error||"EDITOR_UNAVAILABLE");apply(r);}
  catch(e){setError(String(e.message||e));}finally{locked.current=false;setBusy(false);}
 }
 function refresh(){call("list",{},r=>{setEntries(Array.isArray(r.entries)?r.entries:[]);setRoot(r.root||"");setReady(r.native_ready===true);setRevision(x=>x+1);});}
 useEffect(()=>{refresh();let live=true;kernel.call("code_editor","agent_draft",{}).then(r=>{if(live&&r?.ok){setAgentDraft(r.draft||null);setAgentFile(0);}}).catch(()=>{});return()=>{live=false;};},[kernel.call,kernel.bridge]);
 function focusExplorer(){setExplorerOpen(true);requestAnimationFrame(()=>filterRef.current?.focus());}
 function open(path,line){const existing=panes.find(id=>paneRefs.current[id]?.path()===path);const target=existing??active;setActive(target);paneRefs.current[target]?.open(path,line);}
 function addPane(){if(panes.length>=3)return;const id=nextPane.current++;setPanes(old=>[...old,id]);setActive(id);}
 function removePane(id){if(panes.length<=1||paneRefs.current[id]?.busy())return;if(paneRefs.current[id]?.hasDraft()&&!window.confirm("Fechar painel e descartar seus rascunhos em RAM?"))return;const remaining=panes.filter(x=>x!==id);setPanes(remaining);if(active===id)setActive(remaining[0]);}
 function leave(){if(panes.some(id=>paneRefs.current[id]?.busy()))return;if(panes.some(id=>paneRefs.current[id]?.hasDraft())&&!window.confirm("Sair do editor e descartar rascunhos em RAM?"))return;onClose();}
 function addTerminal(){if(terminals.length>=3)return;const id=nextTerminal.current++;setTerminals(old=>[...old,id]);setTerminalOpen(true);}
 function removeTerminal(id){if(!window.confirm("Fechar este painel e encerrar sua sessão PowerShell, se aberta?"))return;setTerminals(old=>old.filter(x=>x!==id));}
 function toggleTerminal(){if(terminals.length===0)addTerminal();else setTerminalOpen(x=>!x);}
 function sizing(axis,value,set,lo,hi,sign=1){
  const size=()=>Math.max(1,axis==="x"?workspaceRef.current?.clientWidth||1:rootRef.current?.clientHeight||1);
  return {onStart:()=>{const total=size();return delta=>set(clamp(value+sign*100*delta/total,lo,hi));},onDelta:delta=>set(clamp(value+sign*100*delta/size(),lo,hi))};
 }
 return <div className="bn-native-editor bn-ide" ref={rootRef} aria-label="Editor de código BRAINNET">
 <header className="bn-ed-header"><div><strong>Editor</strong><small title={root}> · Projeto local</small></div><div className="bn-ed-tools">
 <button type="button" className="bn-ed-action" aria-pressed={explorerOpen} onClick={()=>setExplorerOpen(x=>!x)}>▥ Arquivos</button>
 <button type="button" className="bn-ed-action" disabled={panes.length>=3} onClick={addPane}>＋ Código ({panes.length}/3)</button>
 <button type="button" className="bn-ed-action" onClick={()=>setCodeAxis(x=>x==="x"?"y":"x")} title="Alternar orientação dos códigos">{codeAxis==="x"?"▥ Colunas":"▤ Linhas"}</button>
 <button type="button" className="bn-ed-action" aria-pressed={chatOpen} onClick={()=>setChatOpen(x=>!x)}>BRAINNET</button>
 {agentDraft&&<button type="button" className="bn-ed-action" aria-expanded={proposalOpen} onClick={()=>setProposalOpen(x=>!x)}>Proposta BRAINNET ●</button>}
 <button type="button" className="bn-ed-action" aria-pressed={terminalOpen} onClick={toggleTerminal}>›_ Terminal</button>
 <button type="button" className="bn-ed-action" onClick={leave}>Voltar ao chat</button></div></header>
 {error&&<p role="alert">{error} <button style={btn} disabled={busy} onClick={refresh}>Atualizar</button></p>}
  {agentDraft&&<section hidden={!proposalOpen} aria-label="Projeto proposto pela BRAINNET" style={{display:"flex",flexDirection:"column",gap:5,minHeight:0,maxHeight:"55%",border:"1px solid var(--edge)",borderRadius:8,padding:8}}><strong>Projeto proposto pela BRAINNET</strong><small>{agentDraft.model||"Modelo local"} · sintaxe Python válida · testes não executados. Revise os dois arquivos antes de criar.</small><nav style={{display:"flex",gap:5}}>{agentDraft.files.map((file,i)=><button key={file.path} style={{...btn,borderColor:agentFile===i?"var(--cyan)":"var(--edge)"}} onClick={()=>setAgentFile(i)}>{file.path}</button>)}</nav><pre style={{flex:1,minHeight:0,overflow:"auto",whiteSpace:"pre",margin:0,fontSize:12}}>{agentDraft.files[agentFile]?.text}</pre><div style={{display:"flex",gap:6,flexWrap:"wrap"}}><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Criar os dois arquivos novos na raiz do projeto, em BRAINNET_GENERATED/"+agentDraft.id+"? Esta pasta é local e ignorada pelo Git para não bloquear atualizações. Nenhum código será executado."))call("agent_create",{id:agentDraft.id},r=>{setCreatedFiles(r.paths);setAgentDraft(null);});}}>Criar arquivos após revisão</button><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Descartar este rascunho em RAM?"))call("agent_discard",{id:agentDraft.id},()=>setAgentDraft(null));}}>Descartar rascunho</button></div></section>}
 {createdFiles.length>0&&<div role="status"><strong>Arquivos criados · testes ainda não executados</strong><div style={{display:"flex",flexWrap:"wrap",gap:5}}>{createdFiles.map(path=><button key={path} style={btn} disabled={busy} onClick={()=>open(path)}>{path.split("/").at(-1)}</button>)}<button style={btn} onClick={refresh} disabled={busy}>Atualizar explorador</button></div></div>}

 <div className="bn-ide-workspace" ref={workspaceRef}>
 <aside className="bn-ed-explorer" hidden={!explorerOpen} style={{flexBasis:explorerWidth+"%"}}>
 <div className="bn-ed-filebar"><strong>Explorador</strong><button type="button" className="bn-ed-action" disabled={busy} onClick={refresh}>↻</button></div>
 <input ref={filterRef} className="bn-ed-search" placeholder="Filtrar arquivos…" aria-label="Filtrar arquivos carregados" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <div style={{flex:1,minHeight:0,overflow:"auto"}}><ProjectExplorer key={revision} kernel={kernel} root={root} entries={entries} filter={filter} onOpen={open} disabled={busy} activePath={panePaths[active]}/></div></aside>
 {explorerOpen&&<ResizeHandle axis="x" label="Largura do explorador" {...sizing("x",explorerWidth,setExplorerWidth,12,34)}/>}
 <div className="bn-ide-codegroup"><SplitStrip axis={codeAxis} items={panes.map(id=>({id,content:<div className="bn-ide-code-slot"><div className="bn-ide-slot-actions">{panes.length>1&&<button type="button" className="bn-ed-action" aria-label={"Fechar painel "+id} onClick={()=>removePane(id)}>×</button>}</div><EditorDocumentPane ref={el=>{if(el)paneRefs.current[id]=el;else delete paneRefs.current[id];}} kernel={kernel} id={id} active={active===id} onActivate={()=>setActive(id)} onFocusExplorer={focusExplorer} onShowChat={()=>setChatOpen(true)} showChat={chatOpen} chatHost={chatHost} onPathChange={onPathChange}/></div>}))}/></div>
 {chatOpen&&<ResizeHandle axis="x" label="Largura do chat" {...sizing("x",chatWidth,setChatWidth,20,42,-1)}/>}
 <aside className="bn-ide-chat" hidden={!chatOpen} style={{flexBasis:chatWidth+"%"}} ref={setChatHost}/>
 </div>
 {terminalOpen&&terminals.length>0&&<ResizeHandle axis="y" label="Altura dos terminais" {...sizing("y",terminalHeight,setTerminalHeight,18,60,-1)}/>}
 <div className="bn-ide-terminals" hidden={!terminalOpen||terminals.length===0} style={{flexBasis:terminalHeight+"%"}}>
 <div className="bn-ed-filebar"><strong>Terminais PowerShell</strong><div className="bn-ed-tools"><button type="button" className="bn-ed-action" disabled={terminals.length>=3} onClick={addTerminal}>＋ Terminal ({terminals.length}/3)</button><button type="button" className="bn-ed-action" onClick={()=>setTerminalAxis(x=>x==="x"?"y":"x")}>{terminalAxis==="x"?"Colunas":"Linhas"}</button><button type="button" className="bn-ed-action" onClick={()=>setTerminalOpen(false)}>Ocultar</button></div></div>
 <SplitStrip axis={terminalAxis} items={terminals.map(id=>({id,content:<div className="bn-ide-terminal-slot"><div className="bn-ed-filebar"><small>PowerShell {id}</small><button type="button" className="bn-ed-action" aria-label={"Fechar terminal "+id} onClick={()=>removeTerminal(id)}>×</button></div><EditorTerminal kernel={kernel} onRefresh={refresh} root={root} onJump={open}/></div>}))}/>
 </div>
 <footer className="bn-ed-status"><span>{root||"Projeto local"}</span><span>Painel {active} · {panes.length} código(s)</span><span>{ready?"Revisão nativa disponível":"Revisão nativa indisponível"}</span></footer>
 </div>;
}
