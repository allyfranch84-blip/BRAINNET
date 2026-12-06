import React,{useEffect,useState,useRef} from "react";
import EditorTerminal from "./EditorTerminal.jsx";
import ProjectExplorer from "./ProjectExplorer.jsx";
import {CodeSurface,ReferencePane} from "./EditorCodeSurface.jsx";
import {boundedLine} from "./editorWorkspace.mjs";
import "./nativeEditor.css";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const input={...btn,width:"100%"};
export default function NativeCodeEditor({kernel,onClose}){
 const [entries,setEntries]=useState([]),[root,setRoot]=useState(""),[revision,setRevision]=useState(0),[filter,setFilter]=useState(""),[doc,setDoc]=useState(null);
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [first,setFirst]=useState(1),[last,setLast]=useState(1),[replacement,setReplacement]=useState("");
 const [instruction,setInstruction]=useState(""),[audit,setAudit]=useState(null),[preview,setPreview]=useState(null),[saved,setSaved]=useState("");
 const [tabs,setTabs]=useState([]),[terminalOpen,setTerminalOpen]=useState(true);
 const drafts=useRef(new Map()),locked=useRef(false);
 const [agentDraft,setAgentDraft]=useState(null),[agentFile,setAgentFile]=useState(0),[createdFiles,setCreatedFiles]=useState([]);
 const [auditOpen,setAuditOpen]=useState(false),[controlsOpen,setControlsOpen]=useState(false);
 const [reference,setReference]=useState(null),[jump,setJump]=useState(""),[focusLine,setFocusLine]=useState(null),[loadedFirst,setLoadedFirst]=useState(1),[loadedLast,setLoadedLast]=useState(1),[original,setOriginal]=useState("");
 const changedRange=+first!==loadedFirst||+last!==loadedLast;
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
 function goLine(d,line){const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}chooseRange(d,Math.max(1,n-10),Math.min(d.lines,n+29));setFocusLine({line:n});}
 function jumpTo(d,line){const n=boundedLine(line,d.lines);if(!n){setError("Linha fora do arquivo");return;}if(n>=loadedFirst&&n<=loadedLast){setFocusLine({line:n});return;}if(allowReplace())goLine(d,n);}
 function open(path,line){
   if(locked.current)return;
   if(doc?.path===path){if(line)jumpTo(doc,line);return;}
   if(doc)drafts.current.set(doc.path,snapshot());
   call("open",{name:path},r=>{setDoc(r);setReady(r.native_ready);setTabs(old=>old.includes(path)?old:[...old,path]);
     const cached=drafts.current.get(path);
     if(cached&&cached.sha===r.sha){setFirst(cached.first);setLast(cached.last);setLoadedFirst(cached.loadedFirst??cached.first);setLoadedLast(cached.loadedLast??cached.last);setOriginal(cached.original??cached.replacement);setReplacement(cached.replacement);setInstruction(cached.instruction);setAudit(cached.audit);setPreview(cached.preview);setSaved(cached.saved);}
     else chooseRange(r,1,Math.min(40,r.lines));
     setFocusLine(null);if(line){const n=boundedLine(line,r.lines);if(n&&cached&&cached.sha===r.sha){if(n>=cached.loadedFirst&&n<=cached.loadedLast)setFocusLine({line:n});else if(cached.replacement===cached.original||window.confirm("Abrir outro trecho deste arquivo e substituir o rascunho em RAM?"))goLine(r,n);}else if(n)goLine(r,n);}
   
   });
 }
 function closeTab(path){if(doc?.path===path){drafts.current.set(path,snapshot());const next=tabs.filter(x=>x!==path).at(-1);if(next)open(next);else setDoc(null);}setTabs(old=>old.filter(x=>x!==path));}
 const args=()=>({name:doc.path,sha:doc.sha,first:loadedFirst,last:loadedLast});
 function model(mode){call("suggest",{...args(),instruction,mode},r=>{setAudit(r);if(mode==="propose"){setReplacement(r.replacement);setPreview(null);setSaved("");}});}
 function verify(){call("preview",{...args(),replacement},r=>{setPreview(r);setSaved("");});}
 return <div className="bn-native-editor" role="dialog" aria-label="Editor de código BRAINNET" style={{height:"100%",minHeight:0,display:"flex",flexDirection:"column",gap:6,padding:8,background:"var(--surface,#161b25)",color:"var(--text)",border:"1px solid var(--edge)",borderRadius:15,boxShadow:"0 12px 60px #0009"}}>
 <header style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><strong>Editor BRAINNET · Rust</strong><div style={{display:"flex",gap:6}}><button style={btn} onClick={()=>setTerminalOpen(x=>!x)}>{terminalOpen?"Ocultar terminal":"Mostrar terminal"}</button><button style={btn} onClick={onClose}>Voltar ao chat</button></div></header>
 <small>{ready?"Motor nativo disponível":"Compile o motor Rust para habilitar prévia e rascunhos."} · Fontes da instalação local · Propostas salvas como rascunhos.</small>
 {error&&<p role="alert">{error} <button style={btn} disabled={busy} onClick={refresh}>Tentar novamente</button></p>}
 {agentDraft&&<section aria-label="Projeto proposto pela BRAINNET" style={{display:"flex",flexDirection:"column",gap:5,minHeight:0,maxHeight:"55%",border:"1px solid var(--edge)",borderRadius:8,padding:8}}><strong>Projeto proposto pela BRAINNET</strong><small>{agentDraft.model||"Modelo local"} · sintaxe Python válida · testes não executados. Revise os dois arquivos antes de criar.</small><nav style={{display:"flex",gap:5}}>{agentDraft.files.map((file,i)=><button key={file.path} style={{...btn,borderColor:agentFile===i?"var(--cyan)":"var(--edge)"}} onClick={()=>setAgentFile(i)}>{file.path}</button>)}</nav><pre style={{flex:1,minHeight:0,overflow:"auto",whiteSpace:"pre",margin:0,fontSize:12}}>{agentDraft.files[agentFile]?.text}</pre><div style={{display:"flex",gap:6,flexWrap:"wrap"}}><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Criar os dois arquivos novos na raiz do projeto, em BRAINNET_GENERATED/"+agentDraft.id+"? Esta pasta é local e ignorada pelo Git para não bloquear atualizações. Nenhum código será executado."))call("agent_create",{id:agentDraft.id},r=>{setCreatedFiles(r.paths);setAgentDraft(null);});}}>Criar arquivos após revisão</button><button style={btn} disabled={busy} onClick={()=>{if(window.confirm("Descartar este rascunho em RAM?"))call("agent_discard",{id:agentDraft.id},()=>setAgentDraft(null));}}>Descartar rascunho</button></div></section>}
 {createdFiles.length>0&&<div role="status"><strong>Arquivos criados · testes ainda não executados</strong><div style={{display:"flex",flexWrap:"wrap",gap:5}}>{createdFiles.map(path=><button key={path} style={btn} disabled={busy} onClick={()=>open(path)}>{path.split("/").at(-1)}</button>)}<button style={btn} onClick={refresh} disabled={busy}>Atualizar explorador</button></div></div>}
 <div style={{display:"grid",gridTemplateColumns:"minmax(145px,19%) minmax(0,1fr)",gap:8,flex:1,minHeight:0}}>
 <aside style={{display:"flex",flexDirection:"column",minHeight:0,minWidth:0,overflow:"hidden",borderRight:"1px solid var(--edge)",paddingRight:6}}>
 <div style={{display:"flex",alignItems:"center",justifyContent:"space-between"}}><strong>EXPLORADOR</strong><button type="button" style={btn} disabled={busy} onClick={refresh}>↻</button></div>
 <input style={input} placeholder="Filtrar arquivos abertos na árvore..." aria-label="Filtrar arquivos" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <div style={{flex:1,minHeight:0,overflow:"auto"}}><ProjectExplorer key={revision} kernel={kernel} root={root} entries={entries} filter={filter} onOpen={open} disabled={busy}/></div>
 </aside>
 <div style={{display:"grid",gridTemplateColumns:reference?"minmax(0,1fr) minmax(0,1fr)":"minmax(0,1fr)",gap:8,minHeight:0,minWidth:0}}><section className="bn-code-main" style={{display:"flex",flexDirection:"column",overflow:"hidden",minHeight:0,minWidth:0,gap:5}}>
 <nav aria-label="Abas de código" style={{display:"flex",gap:4,overflowX:"auto",flexShrink:0,marginBottom:0}}>{tabs.map(path=><span key={path} style={{display:"inline-flex",flexShrink:0}}><button style={{...btn,borderColor:doc?.path===path?"var(--cyan)":"var(--edge)",whiteSpace:"nowrap"}} disabled={busy} title={path} onClick={()=>open(path)}>{path.split("/").at(-1)}</button><button style={btn} disabled={busy} aria-label={"Fechar "+path} onClick={()=>closeTab(path)}>×</button></span>)}</nav>
 {!doc?<p>Selecione um módulo para inspecionar e editar um trecho.</p>:<>
 <div style={{display:"flex",gap:6,alignItems:"center",flexWrap:"wrap"}}><strong className="bn-code-path" title={doc.path}>{doc.path}</strong><button style={btn} onClick={()=>setReference(doc)}>{reference?"Atualizar referência":"Dividir editor"}</button><button style={btn} aria-expanded={controlsOpen} onClick={()=>setControlsOpen(x=>!x)}>Trecho / símbolos</button><button style={btn} aria-expanded={auditOpen} onClick={()=>setAuditOpen(x=>!x)}>{auditOpen?"Ocultar auditoria":"Auditoria local"}</button></div><form style={{display:"flex",gap:6,alignItems:"center",margin:0,flexShrink:0}} onSubmit={e=>{e.preventDefault();jumpTo(doc,jump);}}><input style={{...btn,width:115}} aria-label="Ir à linha" type="number" min="1" max={doc.lines} value={jump} onChange={e=>setJump(e.target.value)} placeholder="Linha"/><button style={btn} disabled={busy}>Ir à linha</button><small>{doc.lines} linhas · trecho {loadedFirst}–{loadedLast}</small></form><div className="bn-editor-controls" hidden={!controlsOpen}><small>SHA-256 {doc.sha.slice(0,16)}</small>
 <select style={input} disabled={busy} aria-label="Símbolo Python" value="" onChange={e=>{const symbol=e.target.value===""?null:doc.symbols[Number(e.target.value)];if(symbol&&allowReplace())chooseRange(doc,symbol.first,symbol.last);}}>
 <option value="">Selecionar função ou classe</option>{doc.symbols.map((s,i)=><option value={i} key={i}>{s.name} · {s.first}–{s.last}</option>)}</select>
 <div style={{display:"flex",gap:6,alignItems:"center",margin:"8px 0"}}>
 <label>De <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={first} onChange={e=>{setFirst(e.target.value);setPreview(null);setSaved("");}}/></label>
 <label>até <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={last} onChange={e=>{setLast(e.target.value);setPreview(null);setSaved("");}}/></label>
 <button style={btn} disabled={busy||!Number.isInteger(+first)||!Number.isInteger(+last)||+first<1||+last<+first||+last>doc.lines} onClick={()=>{if(allowReplace())chooseRange(doc,+first,+last);}}>Carregar trecho</button></div></div>
 {changedRange&&<small>Carregue o novo intervalo antes de validar.</small>}<CodeSurface path={doc.path} value={replacement} first={loadedFirst} disabled={busy} focusLine={focusLine} onChange={v=>{setReplacement(v);setPreview(null);setSaved("");}}/>
 <div className="bn-editor-audit" hidden={!auditOpen}><label>Instrução ao modelo local<textarea style={input} rows={3} maxLength={700} disabled={busy} value={instruction} onChange={e=>setInstruction(e.target.value)} placeholder="Identifique um erro de lógica e proponha uma correção mínima."/></label>
 <div style={{display:"flex",flexWrap:"wrap",gap:7}}>
 <button style={btn} disabled={busy||changedRange||!instruction.trim()} onClick={()=>model("audit")}>Auditar com modelo local</button>
 <button style={btn} disabled={busy||changedRange||!instruction.trim()} onClick={()=>model("propose")}>Propor alteração</button>
 <button style={btn} disabled={busy||changedRange||!ready} onClick={verify}>Validar prévia em Rust</button>
 </div>
 {busy&&<p role="status">Processando operação local...</p>}
 {audit&&<div><h4>Análise não verificada</h4><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{audit.analysis}</p><small>{audit.model} · {Math.round(audit.elapsed_ms)} ms · {audit.output_tokens??"—"} tokens</small></div>}
 {preview&&<div><h4>Diferenças · {preview.syntax}</h4>{preview.diagnostic&&<p role="alert">{preview.diagnostic.message} · linha {preview.diagnostic.line}<button style={btn} disabled={!preview.diagnostic.line||preview.diagnostic.line<loadedFirst||preview.diagnostic.line>=loadedFirst+replacement.split("\n").length} onClick={()=>setFocusLine({line:preview.diagnostic.line})}>Ir à linha da prévia</button><small> A posição pertence ao candidato; pode divergir da fonte original.</small></p>}<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:12}}>{preview.diff}</pre><small>Rust · {preview.elapsed_ms} ms · prévia, não teste funcional</small><div><button style={btn} disabled={busy||changedRange||preview.syntax==="AST_INVALID"} onClick={()=>call("save_draft",{...args(),replacement,candidate_sha:preview.candidate_sha},r=>setSaved(r.draft_id))}>Salvar rascunho para revisão</button></div></div>}
 {saved&&<p role="status">Rascunho {saved} salvo. Fonte original intacta.</p>}</div>
 </>}
 </section>{reference&&<ReferencePane key={reference.path+reference.sha} doc={reference} onClose={()=>setReference(null)}/>}</div></div><div style={{display:terminalOpen?"flex":"none",flex:"0 0 20%",minHeight:105,maxHeight:230}}><EditorTerminal kernel={kernel} onRefresh={refresh} root={root} onJump={open}/></div></div>;
}
