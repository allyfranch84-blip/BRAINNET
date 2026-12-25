import React,{useState,useRef,useEffect,useCallback} from "react";
import EditorTerminal from "./EditorTerminal.jsx";
import ProjectExplorer from "./ProjectExplorer.jsx";
import EditorDocumentPane from "./EditorDocumentPane.jsx";
import {ResizeHandle,SplitStrip} from "./EditorSplitStrip.jsx";
import {selectTerminal,closeTerminal} from "./editorSessionLayout.mjs";
import "./nativeEditor.css";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
export default function NativeCodeEditor({kernel,initialPath,onClose,messages=[],runEditorTurn,pendingChat=false,fallbackChat=null,chatScope=null}){
 const [entries,setEntries]=useState([]),[root,setRoot]=useState(""),[revision,setRevision]=useState(0),[filter,setFilter]=useState("");
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [agentDraft,setAgentDraft]=useState(null),[agentFile,setAgentFile]=useState(0),[createdFiles,setCreatedFiles]=useState([]),[proposalOpen,setProposalOpen]=useState(false);
 const [panes,setPanes]=useState([1]),[active,setActive]=useState(1),[codeAxis,setCodeAxis]=useState("x"),[panePaths,setPanePaths]=useState({});
 const [terminals,setTerminals]=useState([]),[visibleTerminals,setVisibleTerminals]=useState([]),[activeTerminal,setActiveTerminal]=useState(null),[terminalOpen,setTerminalOpen]=useState(false),[terminalAxis,setTerminalAxis]=useState("x");
 const [terminalStarting,setTerminalStarting]=useState(false),[terminalStates,setTerminalStates]=useState({}),[dragging,setDragging]=useState(false);
 const terminalInitial=useRef(new Map()),terminalStartLock=useRef(false),editorAlive=useRef(true),draggedTab=useRef(null),pendingDrop=useRef(null);
 useEffect(()=>{editorAlive.current=true;return()=>{editorAlive.current=false;};},[]);
 const onTerminalState=useCallback((id,status)=>setTerminalStates(old=>old[id]===status?old:{...old,[id]:status}),[]);
 const [explorerOpen,setExplorerOpen]=useState(true),[chatOpen,setChatOpen]=useState(true),[chatHost,setChatHost]=useState(null);
 const [explorerWidth,setExplorerWidth]=useState(19),[chatWidth,setChatWidth]=useState(30),[terminalHeight,setTerminalHeight]=useState(30);
 const rootRef=useRef(null),workspaceRef=useRef(null),filterRef=useRef(null),paneRefs=useRef({}),locked=useRef(false),nextPane=useRef(2),nextTerminal=useRef(1);
 const onPathChange=useCallback((id,path)=>setPanePaths(old=>old[id]===path?old:{...old,[id]:path}),[]);
 async function call(op,args={},apply=()=>{}){
  if(locked.current)return;locked.current=true;setBusy(true);setError("");
  try{const r=await kernel.call("code_editor",op,args);if(!r?.ok)throw Error(r?.error||"EDITOR_UNAVAILABLE");apply(r);}
  catch(e){setError(String(e.message||e));}finally{locked.current=false;setBusy(false);}
 }
 function refresh(){call("list",{},r=>{setEntries(Array.isArray(r.entries)?r.entries:[]);setRoot(r.root||"");setReady(r.native_ready===true);setRevision(x=>x+1);});}
 useEffect(()=>{refresh();},[kernel.call,kernel.bridge]);
 useEffect(()=>{setAgentDraft(null);setCreatedFiles([]);setProposalOpen(false);},[chatScope]);
 useEffect(()=>{if(pendingChat)return;let live=true;kernel.call("code_editor","agent_draft",{}).then(r=>{if(live&&r?.ok){setAgentDraft(r.draft||null);setAgentFile(0);if(r.draft)setProposalOpen(true);}}).catch(()=>{});return()=>{live=false;};},[kernel.call,kernel.bridge,chatScope,pendingChat]);
 function focusExplorer(){setExplorerOpen(true);requestAnimationFrame(()=>filterRef.current?.focus());}
 function open(path,line){const existing=panes.find(id=>paneRefs.current[id]?.path()===path);const target=existing??active;setActive(target);paneRefs.current[target]?.open(path,line);}
 const openedLink=useRef(null);
 useEffect(()=>{
   if(initialPath&&revision>0&&openedLink.current!==initialPath){
     openedLink.current=initialPath;
     open(initialPath);
   }
 },[initialPath,revision]);
 function addPane(){if(panes.length>=3)return;const id=nextPane.current++;setPanes(old=>[...old,id]);setActive(id);}
 function removePane(id){if(panes.length<=1||paneRefs.current[id]?.busy())return;if(paneRefs.current[id]?.hasDraft()&&!window.confirm("Fechar painel e descartar seus rascunhos em RAM?"))return;const remaining=panes.filter(x=>x!==id);setPanes(remaining);if(active===id)setActive(remaining[0]);}
 function leave(){if(panes.some(id=>paneRefs.current[id]?.busy()))return;if(panes.some(id=>paneRefs.current[id]?.hasDraft())&&!window.confirm("Sair do editor e descartar rascunhos em RAM?"))return;onClose();}
 async function addTerminal(e){
  if(!e?.nativeEvent?.isTrusted||terminalStartLock.current||kernel.bridge!=="pywebview")return;
  terminalStartLock.current=true;setTerminalStarting(true);setError("");
  try{
   const result=await kernel.call("editor_powershell","open",{});
   if(!result?.ok)throw Error(result?.error||"PowerShell indisponível");
   if(!editorAlive.current){await kernel.call("editor_powershell","close",{session:result.session});return;}
   const id=nextTerminal.current++;terminalInitial.current.set(id,result);
   setTerminals(old=>[...old,id]);setVisibleTerminals(old=>selectTerminal(old,id,activeTerminal));setActiveTerminal(id);setTerminalOpen(true);
  }catch(e){if(editorAlive.current)setError(String(e.message||e));}
  finally{terminalStartLock.current=false;if(editorAlive.current)setTerminalStarting(false);}
 }
 function chooseTerminal(id,split=false){if(split&&visibleTerminals.length>=3&&!visibleTerminals.includes(id))return;setVisibleTerminals(old=>selectTerminal(old,id,activeTerminal,split));setActiveTerminal(id);setTerminalOpen(true);}
 function hideTerminal(id){if(visibleTerminals.length<=1)return;const next=visibleTerminals.filter(x=>x!==id);setVisibleTerminals(next);if(activeTerminal===id)setActiveTerminal(next[0]);}
 function removeTerminal(id){if(!window.confirm("Encerrar esta sessão PowerShell?"))return;const remaining=terminals.filter(x=>x!==id),next=closeTerminal(visibleTerminals,id,remaining);setTerminals(remaining);setVisibleTerminals(next);if(activeTerminal===id)setActiveTerminal(next[0]??null);terminalInitial.current.delete(id);setTerminalStates(old=>{const copy={...old};delete copy[id];return copy;});}
 function toggleTerminal(){setTerminalOpen(x=>!x);}
 function beginTabDrag(e,id,path){if(paneRefs.current[id]?.busy()){e.preventDefault();return;}draggedTab.current={id,path};e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("application/x-brainnet-tab","internal");setDragging(true);}
 function endTabDrag(){draggedTab.current=null;setDragging(false);}
 function moveTab(move,target){const source=paneRefs.current[move.id],dest=paneRefs.current[target];if(!source||!dest||source===dest||source.busy()||dest.busy())return false;const bundle=source.exportTab(move.path);if(!bundle||!dest.acceptTab(move.path,bundle))return false;source.detachTab(move.path);setActive(target);return true;}
 function dropTab(e,target){if(!draggedTab.current)return;e.preventDefault();e.stopPropagation();const move=draggedTab.current;endTabDrag();if(!moveTab(move,target)&&move.id!==target)setError("Não foi possível mover a aba. O destino pode já ter este arquivo ou estar ocupado.");}
 function dropNewPane(e){if(!draggedTab.current||panes.length>=3)return;e.preventDefault();e.stopPropagation();const move=draggedTab.current;endTabDrag();const id=nextPane.current++;pendingDrop.current={move,id};setPanes(old=>[...old,id]);}
 useEffect(()=>{const pending=pendingDrop.current;if(pending&&panes.includes(pending.id)){pendingDrop.current=null;if(!moveTab(pending.move,pending.id)){setPanes(old=>old.filter(x=>x!==pending.id));setError("A aba não foi movida; o original foi preservado.");}}},[panes]);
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
  {agentDraft&&<section hidden={!proposalOpen} aria-label="Projeto proposto pela BRAINNET" style={{display:"flex",flexDirection:"column",gap:5,minHeight:0,maxHeight:"55%",border:"1px solid var(--edge)",borderRadius:8,padding:8}}><strong>{agentDraft.ready===false?"Projeto incompleto · checkpoint preservado":"Projeto proposto pela BRAINNET"}</strong><small>{agentDraft.model||"Modelo local"} · {agentDraft.ready===false?`${agentDraft.files.length} arquivo(s) validados`:(agentDraft.kind==="WEB_STATIC"?"verificação estática; comportamento não testado":"sintaxe Python válida · testes não executados")}. {agentDraft.ready===false?" Digite “continue o projeto” no chat para retomar.":" Revise os arquivos antes de criar."}</small>{agentDraft.plan&&<div style={{maxHeight:110,overflow:"auto"}}><small><strong>Plano:</strong> {agentDraft.plan.objective}</small><ol style={{margin:"4px 0",paddingLeft:20}}>{agentDraft.plan.stages.map(step=><li key={step.id} style={{fontSize:12}}>{step.goal} · {({COMPLETE:"Concluída",STATIC_VERIFIED:"Verificada estaticamente",PARTIAL:"Validação parcial",PAUSED:"Pausada",FAILED:"Falhou",PENDING:"Pendente",RUNNING:"Em andamento"})[step.status]||step.status}</li>)}</ol></div>}<nav style={{display:"flex",gap:5}}>{agentDraft.files.map((file,i)=><button key={file.path} style={{...btn,borderColor:agentFile===i?"var(--cyan)":"var(--edge)"}} onClick={()=>setAgentFile(i)}>{file.path}</button>)}</nav>{agentDraft.files[agentFile]?.validation&&<small>{agentDraft.files[agentFile].validation.includes("UNCHECKED")||agentDraft.files[agentFile].validation.includes("UNCONFIRMED")?"Verificação parcial da sintaxe ou ligação DOM":agentDraft.files[agentFile].validation==="NODE_SYNTAX_CHECKED"?"Sintaxe JS verificada (sem executar)":"Estrutura estática verificada"}</small>}<pre style={{flex:1,minHeight:0,overflow:"auto",whiteSpace:"pre",margin:0,fontSize:12}}>{agentDraft.files[agentFile]?.text||"Nenhum arquivo validado ainda."}</pre><div style={{display:"flex",gap:6,flexWrap:"wrap"}}><button style={btn} disabled={busy||pendingChat||agentDraft.ready===false} onClick={()=>{if(window.confirm("Criar os arquivos novos na raiz do projeto, em BRAINNET_GENERATED/"+agentDraft.id+"? Esta pasta é local e ignorada pelo Git para não bloquear atualizações. Nenhum código será executado."))call("agent_create",{id:agentDraft.id},r=>{setCreatedFiles(r.paths);setAgentDraft(null);});}}>Criar arquivos após revisão</button><button style={btn} disabled={busy||pendingChat} onClick={()=>{if(window.confirm("Descartar este rascunho em RAM?"))call("agent_discard",{id:agentDraft.id},()=>setAgentDraft(null));}}>Descartar rascunho</button></div></section>}
 {createdFiles.length>0&&<div role="status"><strong>Arquivos criados · testes ainda não executados</strong><div style={{display:"flex",flexWrap:"wrap",gap:5}}>{createdFiles.map(path=><button key={path} style={btn} disabled={busy} onClick={()=>open(path)}>{path.split("/").at(-1)}</button>)}<button style={btn} onClick={refresh} disabled={busy}>Atualizar explorador</button></div></div>}

 <div className="bn-ide-workspace" ref={workspaceRef}>
 <aside className="bn-ed-explorer" hidden={!explorerOpen} style={{flexBasis:explorerWidth+"%"}}>
 <div className="bn-ed-filebar"><strong>Explorador</strong><button type="button" className="bn-ed-action" disabled={busy} onClick={refresh}>↻</button></div>
 <input ref={filterRef} className="bn-ed-search" placeholder="Filtrar arquivos…" aria-label="Filtrar arquivos carregados" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <div className="bn-ide-tree-scroll" style={{flex:1,minHeight:0,overflow:"auto"}}><ProjectExplorer key={revision} kernel={kernel} root={root} entries={entries} filter={filter} onOpen={open} disabled={busy} activePath={panePaths[active]}/></div></aside>
 {explorerOpen&&<ResizeHandle axis="x" label="Largura do explorador" {...sizing("x",explorerWidth,setExplorerWidth,12,34)}/>}
 <div className="bn-ide-codegroup"><SplitStrip axis={codeAxis} items={panes.map(id=>({id,content:<div className="bn-ide-code-slot" data-dragging={dragging} onDragOver={e=>{if(draggedTab.current){e.preventDefault();e.dataTransfer.dropEffect="move";}}} onDrop={e=>dropTab(e,id)}><div className="bn-ide-slot-actions">{panes.length>1&&<button type="button" className="bn-ed-action" aria-label={"Fechar painel "+id} onClick={()=>removePane(id)}>×</button>}</div><EditorDocumentPane ref={el=>{if(el)paneRefs.current[id]=el;else delete paneRefs.current[id];}} kernel={kernel} id={id} active={active===id} onActivate={()=>setActive(id)} onFocusExplorer={focusExplorer} onShowChat={()=>setChatOpen(true)} showChat={chatOpen} chatHost={chatHost} messages={messages} runEditorTurn={runEditorTurn} pendingChat={pendingChat} onPathChange={onPathChange} onTabDragStart={beginTabDrag} onTabDragEnd={endTabDrag}/></div>}))}/>{dragging&&panes.length<3&&<div className="bn-ide-new-split" role="region" aria-label="Solte para criar uma divisão" onDragOver={e=>{if(draggedTab.current){e.preventDefault();e.dataTransfer.dropEffect="move";}}} onDrop={dropNewPane}>Solte para dividir</div>}</div>
 {chatOpen&&<ResizeHandle axis="x" label="Largura do chat" {...sizing("x",chatWidth,setChatWidth,20,42,-1)}/>}
 <aside className="bn-ide-chat" hidden={!chatOpen} style={{flexBasis:chatWidth+"%"}} ref={setChatHost}>{!panePaths[active]&&fallbackChat}</aside>
 </div>
 {terminalOpen&&<ResizeHandle axis="y" label="Altura dos terminais" {...sizing("y",terminalHeight,setTerminalHeight,18,60,-1)}/>}
 <div className="bn-ide-terminals" hidden={!terminalOpen} style={{flexBasis:terminalHeight+"%"}}>
 <div className="bn-ed-filebar"><strong>Terminal</strong><div className="bn-ed-tools"><button type="button" className="bn-ed-action" title="Novo PowerShell" aria-label="Novo PowerShell" disabled={terminalStarting||kernel.bridge!=="pywebview"} onClick={addTerminal}>＋</button><button type="button" className="bn-ed-action" onClick={()=>setTerminalAxis(x=>x==="x"?"y":"x")}>{terminalAxis==="x"?"Colunas":"Linhas"}</button><button type="button" className="bn-ed-action" onClick={()=>setTerminalOpen(false)}>×</button></div></div>
 <div className="bn-ide-terminal-workspace">
 <div className="bn-ide-terminal-content">{terminals.length===0&&<div className="bn-ed-empty"><button type="button" className="bn-ed-action" disabled={terminalStarting||kernel.bridge!=="pywebview"} onClick={addTerminal}>{terminalStarting?"Abrindo…":"＋ Novo PowerShell"}</button></div>}
 <SplitStrip axis={terminalAxis} items={terminals.map(id=>({id,visible:visibleTerminals.includes(id),content:<div className="bn-ide-terminal-slot" onPointerDown={()=>setActiveTerminal(id)} onFocus={()=>setActiveTerminal(id)}><EditorTerminal kernel={kernel} onRefresh={refresh} root={root} onJump={open} initialSession={terminalInitial.current.get(id)} visible={terminalOpen&&visibleTerminals.includes(id)} onStatus={status=>onTerminalState(id,status)}/></div>}))}/></div>
 <aside className="bn-ide-terminal-list" aria-label="Sessões PowerShell"><small>{visibleTerminals.length}/3 visíveis · {terminals.length} sessões</small>
 {terminals.map(id=><div key={id} className="bn-ide-session-row" data-active={activeTerminal===id}><button type="button" className="bn-ide-session-select" title={"PowerShell "+id+" · "+(terminalStates[id]||"abrindo")} onClick={()=>chooseTerminal(id)}>›_ PowerShell {id}{terminalStates[id]==="encerrado"?" · fim":""}</button><button type="button" className="bn-ed-action" title={visibleTerminals.includes(id)?"Ocultar divisão":"Exibir em divisão"} aria-label={(visibleTerminals.includes(id)?"Ocultar":"Dividir")+" terminal "+id} disabled={visibleTerminals.includes(id)?visibleTerminals.length<=1:visibleTerminals.length>=3} onClick={()=>visibleTerminals.includes(id)?hideTerminal(id):chooseTerminal(id,true)}>▥</button><button type="button" className="bn-ed-action" aria-label={"Encerrar terminal "+id} onClick={()=>removeTerminal(id)}>×</button></div>)}
 </aside></div>
 </div>
 <footer className="bn-ed-status"><span>{root||"Projeto local"}</span><span>Painel {active} · {panes.length} código(s)</span><span>{ready?"Revisão nativa disponível":"Revisão nativa indisponível"}</span></footer>
 </div>;
}
