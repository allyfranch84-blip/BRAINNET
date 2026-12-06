import React,{useEffect,useState,useRef} from "react";
import EditorTerminal from "./EditorTerminal.jsx";
import ProjectExplorer from "./ProjectExplorer.jsx";
import {CodeSurface,ReferencePane} from "./EditorCodeSurface.jsx";
import {boundedLine} from "./editorWorkspace.mjs";
import {byteCount,editorPage,editorRangeFits} from "./editorNavigation.mjs";
import "./nativeEditor.css";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const input={...btn,width:"100%"};
export default function NativeCodeEditor({kernel,onClose}){
 const [entries,setEntries]=useState([]),[root,setRoot]=useState(""),[revision,setRevision]=useState(0),[filter,setFilter]=useState(""),[doc,setDoc]=useState(null);
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [first,setFirst]=useState(1),[last,setLast]=useState(1),[replacement,setReplacement]=useState("");
 const [instruction,setInstruction]=useState(""),[audit,setAudit]=useState(null),[preview,setPreview]=useState(null),[saved,setSaved]=useState("");
 const [tabs,setTabs]=useState([]),[terminalOpen,setTerminalOpen]=useState(false);
 const [explorerOpen,setExplorerOpen]=useState(true),[terminalLarge,setTerminalLarge]=useState(false),[proposalOpen,setProposalOpen]=useState(false);
 const filterRef=useRef(null),jumpRef=useRef(null);
 const drafts=useRef(new Map()),locked=useRef(false);
 const [agentDraft,setAgentDraft]=useState(null),[agentFile,setAgentFile]=useState(0),[createdFiles,setCreatedFiles]=useState([]);
 const [auditOpen,setAuditOpen]=useState(false),[controlsOpen,setControlsOpen]=useState(false);
 const [reference,setReference]=useState(null),[jump,setJump]=useState(""),[focusLine,setFocusLine]=useState(null),[loadedFirst,setLoadedFirst]=useState(1),[loadedLast,setLoadedLast]=useState(1),[original,setOriginal]=useState("");
 const changedRange=+first!==loadedFirst||+last!==loadedLast;
 const dirty=!!doc&&replacement!==original;
 const rangeFits=!!doc&&editorRangeFits(doc.text,loadedFirst,loadedLast);
 const replacementFits=byteCount(replacement)<=12000;
 const canReview=!!doc&&rangeFits&&replacementFits&&!changedRange;
 const snapshot=()=>({sha:doc.sha,first,last,loadedFirst,loadedLast,original,replacement,instruction,audit,preview,saved});
 async function call(op,args={},apply=()=>{}){
   if(locked.current)return;
   locked.current=true;setBusy(true);setError("");
   try{const r=await kernel.call("code_editor",op,args);if(!r?.ok)throw Error(r?.error||"EDITOR_UNAVAILABLE");apply(r);}
   catch(e){setError(String(e.message||e));}
   finally{locked.current=false;setBusy(false);}
 }
 function refresh(){call("list",{},r=>{setEntries(Array.isArray(r.entries)?r.entries:[]);setRoot(r.root||"");setReady(r.native_ready===true);setRevision(x=>x+1);});}
 useEffect(()=>{refresh();let live=true;kernel.call("code_editor","agent_draft",{}).then(r=>{if(live&&r?.ok){setAgentDraft(r.draft||null);setAgentFile(0);}}).catch(()=>{});return()=>{live=false;};},[kernel.call,kernel.bridge]);
 function chooseRange(d,a,z){
   const all=d.text.split("\n");if(all.at(-1)==="")all.pop();
   const value=all.slice(a-1,z).map((x,i)=>x.replace(/\r$/,"")+((z<all.length||i<z-a||d.text.endsWith("\n"))?"\n":"")).join("");
   setFirst(a);setLast(z);setLoadedFirst(a);setLoadedLast(z);setOriginal(value);setReplacement(value);setFocusLine(null);
   setPreview(null);setAudit(null);setSaved("");
 }
 function allowReplace(){return replacement===original||window.confirm("Substituir o trecho editado em RAM?");}
 function goLine(d,line){const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}let page=editorPage(d.text,Math.max(1,n-10));if(!page||page.last<n)page=editorPage(d.text,n);if(!page)return;chooseRange(d,page.first,page.last);setFocusLine({line:n});}
 function pageStep(direction){if(!doc||busy)return;const page=editorPage(doc.text,direction===-1?loadedFirst-1:loadedLast+1,direction);if(page&&allowReplace())chooseRange(doc,page.first,page.last);}
 function focusFilter(){setExplorerOpen(true);requestAnimationFrame(()=>filterRef.current?.focus());}
 function shortcuts(e){if(!e.ctrlKey||e.altKey||e.shiftKey||e.target.closest(".bn-ed-terminal"))return;const k=e.key.toLowerCase();if(k==="g"&&doc){e.preventDefault();jumpRef.current?.focus();jumpRef.current?.select();}else if(k==="p"){e.preventDefault();focusFilter();}else if(k==="s"&&doc){e.preventDefault();setAuditOpen(true);}}
 function jumpTo(d,line){const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}if(n>=loadedFirst&&n<=loadedLast){setFocusLine({line:n});return;}if(allowReplace())goLine(d,n);}
 function open(path,line){
   if(locked.current)return;
   if(doc?.path===path){if(line)jumpTo(doc,line);return;}
   if(doc)drafts.current.set(doc.path,snapshot());
   call("open",{name:path},r=>{setDoc(r);setReady(r.native_ready);setTabs(old=>old.includes(path)?old:[...old,path]);
     const cached=drafts.current.get(path);
     if(cached&&cached.sha===r.sha){setFirst(cached.first);setLast(cached.last);setLoadedFirst(cached.loadedFirst??cached.first);setLoadedLast(cached.loadedLast??cached.last);setOriginal(cached.original??cached.replacement);setReplacement(cached.replacement);setInstruction(cached.instruction);setAudit(cached.audit);setPreview(cached.preview);setSaved(cached.saved);}
     else {const page=editorPage(r.text,1);chooseRange(r,page?.first??1,page?.last??0);}
     setFocusLine(null);if(line){const n=boundedLine(line,r.lines);if(n&&cached&&cached.sha===r.sha){if(n>=cached.loadedFirst&&n<=cached.loadedLast)setFocusLine({line:n});else if(cached.replacement===cached.original||window.confirm("Abrir outro trecho deste arquivo e substituir o rascunho em RAM?"))goLine(r,n);}else if(n)goLine(r,n);}
   
   });
 }
 function closeTab(path){if(doc?.path===path){drafts.current.set(path,snapshot());const next=tabs.filter(x=>x!==path).at(-1);if(next)open(next);else setDoc(null);}setTabs(old=>old.filter(x=>x!==path));}
 const args=()=>({name:doc.path,sha:doc.sha,first:loadedFirst,last:loadedLast});
 function model(mode){call("suggest",{...args(),instruction,mode},r=>{setAudit(r);if(mode==="propose"){setReplacement(r.replacement);setPreview(null);setSaved("");}});}
 function verify(){call("preview",{...args(),replacement},r=>{setPreview(r);setSaved("");});}
 return <div className="bn-native-editor" aria-label="Editor de código BRAINNET" onKeyDown={shortcuts}>
 <header className="bn-ed-header"><div><strong>Editor</strong><small title={root}> · Projeto local</small></div><div className="bn-ed-tools">
 <button type="button" className="bn-ed-action" aria-pressed={explorerOpen} onClick={()=>setExplorerOpen(x=>!x)}>▥ Arquivos</button>
 {agentDraft&&<button type="button" className="bn-ed-action" aria-expanded={proposalOpen} onClick={()=>setProposalOpen(x=>!x)}>Proposta BRAINNET ●</button>}
 <button type="button" className="bn-ed-action" aria-pressed={terminalOpen} onClick={()=>setTerminalOpen(x=>!x)}>›_ Terminal</button><button type="button" className="bn-ed-action" onClick={onClose}>Voltar ao chat</button></div></header>
 {error&&<p role="alert">{error} <button style={btn} disabled={busy} onClick={refresh}>Tentar novamente</button></p>}
 {agentDraft&&<section hidden={!proposalOpen} aria-label="Projeto proposto pela BRAINNET" style={{display:"flex",flexDirection:"column",gap:5,minHeight:0,maxHeight:"55%",border:"1px solid var(--edge)",borderRadius:8,padding:8}}><strong>Projeto proposto pela BRAINNET</strong><small>{agentDraft.model||"Modelo local"} · sintaxe Python válida · testes não executados. Revise os dois arquivos antes de criar.</small><nav style={{display:"flex",gap:5}}>{agentDraft.files.map((file,i)=><button key={file.path} style={{...btn,borderColor:agentFile===i?"var(--cyan)":"var(--edge)"}} onClick={()=>setAgentFile(i)}>{file.path}</button>)}</nav><pre style={{flex:1,minHeight:0,overflow:"auto",whiteSpace:"pre",margin:0,fontSize:12}}>{agentDraft.files[agentFile]?.text}</pre><div style={{display:"flex",gap:6,flexWrap:"wrap"}}><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Criar os dois arquivos novos na raiz do projeto, em BRAINNET_GENERATED/"+agentDraft.id+"? Esta pasta é local e ignorada pelo Git para não bloquear atualizações. Nenhum código será executado."))call("agent_create",{id:agentDraft.id},r=>{setCreatedFiles(r.paths);setAgentDraft(null);});}}>Criar arquivos após revisão</button><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Descartar este rascunho em RAM?"))call("agent_discard",{id:agentDraft.id},()=>setAgentDraft(null));}}>Descartar rascunho</button></div></section>}
 {createdFiles.length>0&&<div role="status"><strong>Arquivos criados · testes ainda não executados</strong><div style={{display:"flex",flexWrap:"wrap",gap:5}}>{createdFiles.map(path=><button key={path} style={btn} disabled={busy} onClick={()=>open(path)}>{path.split("/").at(-1)}</button>)}<button style={btn} onClick={refresh} disabled={busy}>Atualizar explorador</button></div></div>}
 <div className="bn-ed-workspace" data-explorer={explorerOpen}>
 <aside className="bn-ed-explorer" hidden={!explorerOpen}>
 <div style={{display:"flex",alignItems:"center",justifyContent:"space-between"}}><strong>Explorador</strong><button type="button" style={btn} disabled={busy} onClick={refresh}>↻</button></div>
 <input ref={filterRef} className="bn-ed-search" placeholder="Filtrar arquivos…" aria-label="Filtrar arquivos carregados" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <div style={{flex:1,minHeight:0,overflow:"auto"}}><ProjectExplorer key={revision} kernel={kernel} root={root} entries={entries} filter={filter} onOpen={open} disabled={busy} activePath={doc?.path}/></div>
 </aside>
 <div className="bn-ed-panes" data-reference={!!reference}><section className="bn-code-main">
 <nav className="bn-ed-tabs" aria-label="Abas de código">{tabs.map(path=>{const cached=drafts.current.get(path);const modified=doc?.path===path?dirty:cached&&cached.replacement!==cached.original;return <div key={path} className="bn-ed-tab" data-active={doc?.path===path}><button type="button" disabled={busy} title={path} aria-current={doc?.path===path?"page":undefined} onClick={()=>open(path)}><span className="bn-ed-file-icon">{path.split(".").at(-1).slice(0,4)}</span>{path.split("/").at(-1)}{modified&&<span className="bn-ed-dirty" title="Alteração em RAM">●</span>}</button><button type="button" disabled={busy} aria-label={"Fechar "+path} onClick={()=>closeTab(path)}>×</button></div>})}</nav>
 {!doc?<div className="bn-ed-empty"><span className="bn-ed-empty-icon">&lt;/&gt;</span><h3>Abra um arquivo</h3><p>Escolha um módulo para ler ou editar um trecho.</p><button className="bn-ed-action" onClick={focusFilter}>Explorar arquivos</button><small>Ctrl+P · Filtrar arquivos</small></div>:<>
 <div className="bn-ed-filebar"><div className="bn-ed-breadcrumb" title={doc.path}>{doc.path.split("/").map((part,i,all)=><React.Fragment key={i}>{i>0&&<span aria-hidden="true">›</span>}{i===all.length-1?<strong>{part}</strong>:<span>{part}</span>}</React.Fragment>)}</div><div className="bn-ed-tools"><button type="button" className="bn-ed-action" aria-pressed={!!reference} onClick={()=>setReference(reference?null:doc)}>Referência</button><button type="button" className="bn-ed-action" aria-expanded={controlsOpen} onClick={()=>setControlsOpen(x=>!x)}>Símbolos</button><button type="button" className="bn-ed-action" aria-expanded={auditOpen} onClick={()=>setAuditOpen(x=>!x)}>Revisar</button></div></div>
 <div className="bn-ed-navigation"><button type="button" className="bn-ed-action" aria-label="Trecho anterior" disabled={busy||loadedFirst<=1} onClick={()=>pageStep(-1)}>‹</button><span>{doc.lines?loadedFirst+"–"+loadedLast+" / "+doc.lines:"Arquivo vazio"}</span><button type="button" className="bn-ed-action" aria-label="Próximo trecho" disabled={busy||loadedLast>=doc.lines} onClick={()=>pageStep(1)}>›</button><form onSubmit={e=>{e.preventDefault();jumpTo(doc,jump);}}><input ref={jumpRef} className="bn-ed-line" aria-label="Ir à linha" type="number" min="1" max={doc.lines} value={jump} onChange={e=>setJump(e.target.value)} placeholder="Linha…"/><button className="bn-ed-action" disabled={busy||!doc.lines}>Ir</button></form><span className="bn-ed-draft-label">{dirty?"Alteração em RAM":"Fonte original"}</span></div>
 <div className="bn-editor-controls" hidden={!controlsOpen}><small>SHA-256 {doc.sha.slice(0,16)}</small>
 <select style={input} disabled={busy} aria-label="Símbolo Python" value="" onChange={e=>{const symbol=e.target.value===""?null:doc.symbols[Number(e.target.value)];if(symbol&&allowReplace())chooseRange(doc,symbol.first,symbol.last);}}>
 <option value="">Selecionar função ou classe</option>{doc.symbols.map((s,i)=><option value={i} key={i}>{s.name} · {s.first}–{s.last}</option>)}</select>
 <div style={{display:"flex",gap:6,alignItems:"center",margin:"8px 0"}}>
 <label>De <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={first} onChange={e=>{setFirst(e.target.value);setPreview(null);setSaved("");}}/></label>
 <label>até <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={last} onChange={e=>{setLast(e.target.value);setPreview(null);setSaved("");}}/></label>
 <button style={btn} disabled={busy||!editorRangeFits(doc.text,+first,+last)} onClick={()=>{if(allowReplace())chooseRange(doc,+first,+last);}}>Carregar trecho</button></div></div>
 {changedRange&&<small>Carregue o novo intervalo antes de validar.</small>}{doc.lines>0&&(!rangeFits||!replacementFits)&&<small className="bn-ed-alert">Trecho acima de 12.000 bytes. Selecione um intervalo menor para revisão.</small>}{doc.lines>0?<CodeSurface path={doc.path} value={replacement} first={loadedFirst} disabled={busy} focusLine={focusLine} onChange={v=>{setReplacement(v);setPreview(null);setSaved("");}}/>:<div className="bn-ed-empty">Arquivo vazio · inserção inicial indisponível no motor atual.</div>}
 <div className="bn-editor-audit" hidden={!auditOpen}><div className="bn-ed-filebar"><strong>Revisão de alterações</strong><button className="bn-ed-action" onClick={()=>setAuditOpen(false)} aria-label="Fechar revisão">×</button></div><small>{ready?"Validação Rust disponível.":"Validação Rust indisponível. Compile o motor para salvar rascunhos."} · A fonte original não é sobrescrita.</small><label>Instrução ao modelo local<textarea style={input} rows={3} maxLength={700} disabled={busy} value={instruction} onChange={e=>setInstruction(e.target.value)} placeholder="Identifique um erro de lógica e proponha uma correção mínima."/></label>
 <div style={{display:"flex",flexWrap:"wrap",gap:7}}>
 <button style={btn} disabled={busy||!canReview||!instruction.trim()} onClick={()=>model("audit")}>Auditar com modelo local</button>
 <button style={btn} disabled={busy||!canReview||!instruction.trim()} onClick={()=>model("propose")}>Propor alteração</button>
 <button style={btn} disabled={busy||!canReview||!ready} onClick={verify}>Validar prévia em Rust</button>
 </div>
 {busy&&<p role="status">Processando operação local...</p>}
 {audit&&<div><h4>Análise não verificada</h4><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{audit.analysis}</p><small>{audit.model} · {Math.round(audit.elapsed_ms)} ms · {audit.output_tokens??"—"} tokens</small></div>}
 {preview&&<div><h4>Diferenças · {preview.syntax}</h4>{preview.diagnostic&&<p role="alert">{preview.diagnostic.message} · linha {preview.diagnostic.line}<button style={btn} disabled={!preview.diagnostic.line||preview.diagnostic.line<loadedFirst||preview.diagnostic.line>=loadedFirst+replacement.split("\n").length} onClick={()=>setFocusLine({line:preview.diagnostic.line})}>Ir à linha da prévia</button><small> A posição pertence ao candidato; pode divergir da fonte original.</small></p>}<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:12}}>{preview.diff}</pre><small>Rust · {preview.elapsed_ms} ms · prévia, não teste funcional</small><div><button style={btn} disabled={busy||!canReview||preview.syntax==="AST_INVALID"} onClick={()=>call("save_draft",{...args(),replacement,candidate_sha:preview.candidate_sha},r=>setSaved(r.draft_id))}>Salvar rascunho para revisão</button></div></div>}
 {saved&&<p role="status">Rascunho {saved} salvo. Fonte original intacta.</p>}</div>
 </>}
 </section>{reference&&<ReferencePane key={reference.path+reference.sha} doc={reference} onClose={()=>setReference(null)}/>}</div></div><div className="bn-ed-terminal" hidden={!terminalOpen} data-large={terminalLarge}><div className="bn-ed-terminal-bar"><button type="button" className="bn-ed-action" onClick={()=>setTerminalLarge(x=>!x)}>{terminalLarge?"Restaurar altura":"Ampliar terminal"}</button><button type="button" className="bn-ed-action" onClick={()=>setTerminalOpen(false)} aria-label="Ocultar terminal">×</button></div><EditorTerminal kernel={kernel} onRefresh={refresh} root={root} onJump={open}/></div><footer className="bn-ed-status"><span>{busy?"Operação local em andamento":dirty?"Rascunho em RAM":doc?"Fonte local":"Nenhum arquivo aberto"}</span><span>{doc?doc.path.split(".").at(-1).toUpperCase()+" · UTF-8":""}</span><span>{ready?"Revisão nativa disponível":"Revisão nativa indisponível"}</span></footer></div>;
}
