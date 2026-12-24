import React,{useState,useRef,useEffect,forwardRef,useImperativeHandle} from "react";
import {createPortal} from "react-dom";
import {CodeSurface,ReferencePane} from "./EditorCodeSurface.jsx";
import {boundedLine} from "./editorWorkspace.mjs";
import {byteCount,editorPage,editorRangeFits} from "./editorNavigation.mjs";
import {changedSpan} from "./editorLayout.mjs";
import {SplitStrip} from "./EditorSplitStrip.jsx";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const input={...btn,width:"100%"};
export default forwardRef(function EditorDocumentPane({kernel,id,active,onActivate,onFocusExplorer,onShowChat,showChat,chatHost,messages=[],runEditorTurn,pendingChat=false,onPathChange,onTabDragStart,onTabDragEnd},ref){
 const [doc,setDoc]=useState(null),[ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [first,setFirst]=useState(1),[last,setLast]=useState(1),[replacement,setReplacement]=useState("");
 const [instruction,setInstruction]=useState(""),[preview,setPreview]=useState(null),[saved,setSaved]=useState("");
 const [tabs,setTabs]=useState([]),[controlsOpen,setControlsOpen]=useState(false);
 const [reference,setReference]=useState(null),[jump,setJump]=useState(""),[focusLine,setFocusLine]=useState(null),[loadedFirst,setLoadedFirst]=useState(1),[loadedLast,setLoadedLast]=useState(1),[original,setOriginal]=useState("");
 const [aiCandidate,setAiCandidate]=useState(null),[turns,setTurns]=useState([]),[operation,setOperation]=useState("");
 const drafts=useRef(new Map()),locked=useRef(false),jumpRef=useRef(null);
 const dirty=!!doc&&replacement!==original;
 const changedRange=+first!==loadedFirst||+last!==loadedLast;
 const rangeFits=!!doc&&editorRangeFits(doc.text,loadedFirst,loadedLast);
 const replacementFits=byteCount(replacement)<=12000;
 const canReview=!!doc&&rangeFits&&replacementFits&&!changedRange;
 const canSuggest=!!doc&&editorRangeFits(doc.text,loadedFirst,loadedLast,5000)&&!changedRange;
 const span=aiCandidate!==null&&aiCandidate===replacement?changedSpan(original,replacement):null;
 const snapshot=()=>({doc,sha:doc.sha,first,last,loadedFirst,loadedLast,original,replacement,instruction,preview,saved,aiCandidate,turns});
 async function call(op,args={},apply=()=>{}){
  if(locked.current)return false;
  locked.current=true;setBusy(true);setError("");setOperation(op);
  try{const r=await (op==="suggest"&&runEditorTurn?runEditorTurn(args):kernel.call("code_editor",op,args));if(!r?.ok)throw Error(r?.error||"EDITOR_UNAVAILABLE");apply(r);return true;}
  catch(e){setError(String(e.message||e));return false;}
  finally{locked.current=false;setBusy(false);setOperation("");}
 }
 function chooseRange(d,a,z){
  const all=d.text.split("\n");if(all.at(-1)==="")all.pop();
  const value=all.slice(a-1,z).map((x,i)=>x.replace(/\r$/,"")+((z<all.length||i<z-a||d.text.endsWith("\n"))?"\n":"")).join("");
  setFirst(a);setLast(z);setLoadedFirst(a);setLoadedLast(z);setOriginal(value);setReplacement(value);setFocusLine(null);
  setPreview(null);setSaved("");setAiCandidate(null);setTurns([]);setInstruction("");
 }
 function allowReplace(){return replacement===original||window.confirm("Substituir o trecho editado em RAM?");}
 function goLine(d,line){const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}let page=editorPage(d.text,Math.max(1,n-10),1,120,5000);if(!page||page.last<n)page=editorPage(d.text,n,1,120,5000);if(!page)return;chooseRange(d,page.first,page.last);setFocusLine({line:n});}
 function jumpTo(d,line){if(locked.current)return;const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}if(n>=loadedFirst&&n<=loadedLast){setFocusLine({line:n});return;}if(allowReplace())goLine(d,n);}
 function pageStep(direction){if(!doc||locked.current)return;const page=editorPage(doc.text,direction===-1?loadedFirst-1:loadedLast+1,direction,120,5000);if(page&&allowReplace())chooseRange(doc,page.first,page.last);}
 function open(path,line){
  if(locked.current)return;
  if(doc?.path===path){if(line)jumpTo(doc,line);return;}
  if(doc)drafts.current.set(doc.path,snapshot());
  call("open",{name:path},r=>{
   const cached=drafts.current.get(path);
   if(cached&&cached.sha!==r.sha&&cached.replacement!==cached.original&&!window.confirm("A fonte mudou no disco. Descartar o rascunho antigo?"))return;
   setDoc(r);setReady(r.native_ready);setTabs(old=>old.includes(path)?old:[...old,path]);
   if(cached&&cached.sha===r.sha){
    setFirst(cached.first);setLast(cached.last);setLoadedFirst(cached.loadedFirst);setLoadedLast(cached.loadedLast);setOriginal(cached.original);setReplacement(cached.replacement);setInstruction(cached.instruction);setPreview(cached.preview);setSaved(cached.saved);setAiCandidate(cached.aiCandidate);setTurns(cached.turns);
    setFocusLine(null);if(line){const n=boundedLine(line,r.lines);if(n&&n>=cached.loadedFirst&&n<=cached.loadedLast)setFocusLine({line:n});else if(n&&(cached.replacement===cached.original||window.confirm("Abrir outro trecho e substituir o rascunho em RAM?")))goLine(r,n);}
   }else{drafts.current.delete(path);const page=editorPage(r.text,1,1,120,5000);chooseRange(r,page?.first??1,page?.last??0);if(line)goLine(r,line);}
  });
 }
 function closeTab(path){
  if(locked.current)return;
  if(doc?.path===path){drafts.current.set(path,snapshot());const next=tabs.filter(x=>x!==path).at(-1);if(next)open(next);else setDoc(null);}
  setTabs(old=>old.filter(x=>x!==path));
 }
 function exportTab(path){if(locked.current||!tabs.includes(path))return null;return doc?.path===path?snapshot():drafts.current.get(path)||null;}
 function restoreTab(bundle){setDoc(bundle.doc);setReady(bundle.doc.native_ready);setFirst(bundle.first);setLast(bundle.last);setLoadedFirst(bundle.loadedFirst);setLoadedLast(bundle.loadedLast);setOriginal(bundle.original);setReplacement(bundle.replacement);setInstruction(bundle.instruction);setPreview(bundle.preview);setSaved(bundle.saved);setAiCandidate(bundle.aiCandidate);setTurns(bundle.turns);setFocusLine(null);setReference(null);setError("");}
 function acceptTab(path,bundle){if(locked.current||tabs.includes(path)||!bundle?.doc||bundle.doc.path!==path)return false;const cached=drafts.current.get(path);if(cached&&cached.replacement!==cached.original)return false;if(doc)drafts.current.set(doc.path,snapshot());drafts.current.set(path,bundle);setTabs(old=>[...old,path]);restoreTab(bundle);return true;}
 function detachTab(path){if(locked.current)return false;drafts.current.delete(path);const remaining=tabs.filter(x=>x!==path);setTabs(remaining);if(doc?.path===path){const next=remaining.at(-1),cached=drafts.current.get(next);if(cached?.doc)restoreTab(cached);else{setDoc(null);setReference(null);}}return true;}
 useImperativeHandle(ref,()=>({open,exportTab,acceptTab,detachTab,busy:()=>locked.current,hasDraft:()=>dirty||[...drafts.current.entries()].some(([path,d])=>path!==doc?.path&&d.replacement!==d.original),path:()=>doc?.path}));
 useEffect(()=>{onPathChange(id,doc?.path||"");},[id,doc?.path,onPathChange]);
 const args=()=>({name:doc.path,sha:doc.sha,first:loadedFirst,last:loadedLast});
 async function model(mode){
  if(locked.current||pendingChat||!canSuggest||!instruction.trim())return;
  if(mode==="propose"&&dirty&&!window.confirm("O modelo recebe a fonte original do trecho, não o rascunho em RAM. Substituir o rascunho pela nova proposta?"))return;
  const question=instruction.trim();setInstruction("");
  if(!runEditorTurn)setTurns(old=>[...old.slice(-18),{role:"user",text:question}]);
  const ok=await call("suggest",{...args(),instruction:question,mode},r=>{
   if(!runEditorTurn)setTurns(old=>[...old,{role:"assistant",text:r.analysis,model:r.model,elapsed:r.elapsed_ms}]);
   if(mode==="propose"){setReplacement(r.replacement);setAiCandidate(r.replacement);setPreview(null);setSaved("");}
  });
  if(!ok&&!runEditorTurn)setTurns(old=>[...old,{role:"status",text:"Solicitação não concluída. Consulte o erro retornado."}]);
 }
 function verify(){if(canReview&&ready)call("preview",{...args(),replacement},r=>{setPreview(r);setSaved("");});}
 function shortcuts(e){if(!e.ctrlKey||e.altKey||e.shiftKey)return;const k=e.key.toLowerCase();if(k==="g"&&doc){e.preventDefault();jumpRef.current?.focus();jumpRef.current?.select();}else if(k==="p"){e.preventDefault();onFocusExplorer();}else if(k==="s"&&doc){e.preventDefault();onShowChat();}}
 const visibleTurns=runEditorTurn?messages.filter(m=>m.workspace?.surface==="editor"&&m.workspace.path===doc?.path).map(m=>({...m,role:m.role==="ai"?"assistant":m.role})):turns;
 const defaultMode=()=>/^(?:altere|alterar|edite|editar|corrija|corrigir|implemente|implementar|adicione|adicionar|refatore|refatorar|modifique|modificar|remova|remover|reescreva|reescrever)\b/i.test(instruction.trim())?"propose":"audit";
 const assistant=<div className="bn-ide-chat-inner">
 <header><strong>Especialista · Código</strong><small>Painel {id} {doc?"· "+doc.path:"· Abra um arquivo"}</small></header>
 {!doc?<p>Selecione um arquivo neste painel para enviar uma instrução.</p>:<>
 <small className="bn-ide-chat-context">Linhas {loadedFirst}–{loadedLast} · fonte original no disco · histórico próprio deste arquivo</small>
 <div className="bn-ide-chat-log" aria-live="polite">
 {visibleTurns.length===0&&<p>Peça uma explicação ou alteração neste trecho. A fonte permanece intacta.</p>}
 {visibleTurns.map((t,i)=><div key={i} className="bn-ide-chat-message" data-role={t.role}><strong>{t.role==="user"?"Você":t.role==="assistant"?"BRAINNET":"Estado"}</strong><p>{t.text}</p>{t.model&&<small>{t.model} · {Math.round(t.elapsed||0)} ms · análise não verificada</small>}</div>)}
 {busy&&<div role="status" className="bn-ide-chat-message">{operation==="suggest"?"Aguardando proposta do modelo local…":"Aguardando recibo do Kernel…"}</div>}
 {error&&<p role="alert">{error}</p>}
 {span&&(span.removed>0||span.added>0)&&<div className="bn-ide-change-receipt"><strong>Proposta recebida em RAM</strong><small>Bloco alterado: {span.removed} linhas originais → {span.added} linhas candidatas. Não aplicado ao disco.</small><button type="button" style={btn} disabled={busy} onClick={()=>setFocusLine({line:loadedFirst+Math.min(span.first,Math.max(0,replacement.split("\n").length-1))})}>Localizar alteração</button></div>}
 {span&&span.removed===0&&span.added===0&&<small>A proposta não altera o trecho original.</small>}
 {preview&&<div><h4>Diff · {preview.syntax}</h4>{preview.diagnostic&&<p role="alert">{preview.diagnostic.message} · linha {preview.diagnostic.line}</p>}<pre className="bn-ide-diff">{preview.diff.split("\n").map((line,i)=><span key={i} data-kind={line.startsWith("+")&&!line.startsWith("+++")?"add":line.startsWith("-")&&!line.startsWith("---")?"remove":"context"}>{line+"\n"}</span>)}</pre><small>Prévia Rust · {preview.elapsed_ms} ms · não é teste funcional</small><div><button type="button" style={btn} disabled={busy||!canReview||!ready||preview.syntax==="AST_INVALID"} onClick={()=>call("save_draft",{...args(),replacement,candidate_sha:preview.candidate_sha},r=>setSaved(r.draft_id))}>Salvar rascunho revisado</button></div></div>}
 {saved&&<p role="status">Rascunho {saved} salvo. Fonte original intacta.</p>}
 </div>
 <div className="bn-ide-chat-actions">
 {!canSuggest&&<small>Para enviar ao modelo, selecione em Símbolos um trecho de até 5.000 bytes.</small>}
 <form onSubmit={e=>{e.preventDefault();model(defaultMode());}}><textarea aria-label="Mensagem à BRAINNET" value={instruction} maxLength={700} disabled={busy||pendingChat} onChange={e=>setInstruction(e.target.value)} placeholder="Explique ou solicite uma alteração…" rows={3}/>
 <div className="bn-ed-tools"><button type="button" style={btn} disabled={busy||pendingChat||!canSuggest||!instruction.trim()} onClick={()=>model("audit")}>Explicar</button><button style={btn} disabled={busy||pendingChat||!canSuggest||!instruction.trim()}>Propor alteração</button></div></form>
 <div className="bn-ed-tools"><button type="button" style={btn} disabled={busy||!canReview||!ready||!dirty} onClick={verify}>Validar diff</button><button type="button" style={btn} disabled={busy||!dirty} onClick={()=>{if(allowReplace()){setReplacement(original);setAiCandidate(null);setPreview(null);setSaved("");}}}>Descartar alterações</button></div>
 <small>{ready?"Validação Rust disponível.":"Motor Rust indisponível: validação e gravação do rascunho bloqueadas."} A fonte não é sobrescrita.</small>
 </div></>}
 </div>;
 return <section className="bn-ide-document" data-active={active} onPointerDown={onActivate} onFocus={onActivate} onKeyDown={shortcuts}>
 <div className="bn-ide-document-head"><button type="button" className="bn-ed-action" aria-pressed={active} onClick={onActivate}>Painel {id}{active?" · ativo":""}</button>{dirty&&<small>● Rascunho em RAM</small>}</div>
 {error&&!(active&&showChat)&&<small role="alert">{error}</small>}
 <SplitStrip items={[{id:"code",content:<section className="bn-code-main">
  <nav className="bn-ed-tabs" aria-label="Abas de código">{tabs.map(path=>{const cached=drafts.current.get(path);const modified=doc?.path===path?dirty:cached&&cached.replacement!==cached.original;return <div key={path} className="bn-ed-tab" data-active={doc?.path===path} draggable={!busy} onDragStart={e=>onTabDragStart(e,id,path)} onDragEnd={onTabDragEnd} title="Arraste para mover a aba a outro painel"><button type="button" disabled={busy} title={path} aria-current={doc?.path===path?"page":undefined} onClick={()=>open(path)}><span className="bn-ed-file-icon">{path.split(".").at(-1).slice(0,4)}</span>{path.split("/").at(-1)}{modified&&<span className="bn-ed-dirty" title="Alteração em RAM">●</span>}</button><button type="button" disabled={busy} aria-label={"Fechar "+path} onClick={()=>closeTab(path)}>×</button></div>})}</nav>
 {!doc?<div className="bn-ed-empty"><span className="bn-ed-empty-icon">&lt;/&gt;</span><h3>Abra um arquivo</h3><p>Escolha um módulo para ler ou editar um trecho.</p><button className="bn-ed-action" onClick={onFocusExplorer}>Explorar arquivos</button><small>Selecione um arquivo no explorador</small></div>:<>
 <div className="bn-ed-filebar"><div className="bn-ed-breadcrumb" title={doc.path}>{doc.path.split("/").map((part,i,all)=><React.Fragment key={i}>{i>0&&<span aria-hidden="true">›</span>}{i===all.length-1?<strong>{part}</strong>:<span>{part}</span>}</React.Fragment>)}</div><div className="bn-ed-tools"><button type="button" className="bn-ed-action" aria-pressed={!!reference} onClick={()=>setReference(reference?null:doc)}>Referência</button><button type="button" className="bn-ed-action" aria-expanded={controlsOpen} onClick={()=>setControlsOpen(x=>!x)}>Símbolos</button><button type="button" className="bn-ed-action" aria-expanded={showChat&&active} onClick={()=>{onActivate();onShowChat();}}>BRAINNET</button></div></div>
 <div className="bn-ed-navigation"><button type="button" className="bn-ed-action" aria-label="Trecho anterior" disabled={busy||loadedFirst<=1} onClick={()=>pageStep(-1)}>‹</button><span>{doc.lines?loadedFirst+"–"+loadedLast+" / "+doc.lines:"Arquivo vazio"}</span><button type="button" className="bn-ed-action" aria-label="Próximo trecho" disabled={busy||loadedLast>=doc.lines} onClick={()=>pageStep(1)}>›</button><form onSubmit={e=>{e.preventDefault();jumpTo(doc,jump);}}><input ref={jumpRef} className="bn-ed-line" aria-label="Ir à linha" disabled={busy} type="number" min="1" max={doc.lines} value={jump} onChange={e=>setJump(e.target.value)} placeholder="Linha…"/><button className="bn-ed-action" disabled={busy||!doc.lines}>Ir</button></form><span className="bn-ed-draft-label">{dirty?"Alteração em RAM":"Fonte original"}</span></div>
 <div className="bn-editor-controls" hidden={!controlsOpen}><small>SHA-256 {doc.sha.slice(0,16)}</small>
 <select style={input} disabled={busy} aria-label="Símbolo Python" value="" onChange={e=>{const symbol=e.target.value===""?null:doc.symbols[Number(e.target.value)];if(symbol&&allowReplace())chooseRange(doc,symbol.first,symbol.last);}}>
 <option value="">Selecionar função ou classe</option>{doc.symbols.map((s,i)=><option value={i} key={i}>{s.name} · {s.first}–{s.last}</option>)}</select>
 <div style={{display:"flex",gap:6,alignItems:"center",margin:"8px 0"}}>
 <label>De <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={first} onChange={e=>{setFirst(e.target.value);setPreview(null);setSaved("");}}/></label>
 <label>até <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={last} onChange={e=>{setLast(e.target.value);setPreview(null);setSaved("");}}/></label>
 <button style={btn} disabled={busy||!editorRangeFits(doc.text,+first,+last)} onClick={()=>{if(allowReplace())chooseRange(doc,+first,+last);}}>Carregar trecho</button></div></div>
 {changedRange&&<small>Carregue o novo intervalo antes de validar.</small>}{doc.lines>0&&(!rangeFits||!replacementFits)&&<small className="bn-ed-alert">Trecho acima de 12.000 bytes. Selecione um intervalo menor para revisão.</small>}{doc.lines>0?<CodeSurface path={doc.path} value={replacement} first={loadedFirst} disabled={busy} focusLine={focusLine} changeSpan={span} onChange={v=>{setReplacement(v);setAiCandidate(null);setPreview(null);setSaved("");}}/>:<div className="bn-ed-empty">Arquivo vazio · inserção inicial indisponível no motor atual.</div>}

 </>}</section>},...(reference?[{id:"reference",content:<ReferencePane key={reference.path+reference.sha} doc={reference} onClose={()=>setReference(null)}/>}]:[])]}/>
 {active&&doc&&showChat&&chatHost&&createPortal(assistant,chatHost)}
 </section>;
});
