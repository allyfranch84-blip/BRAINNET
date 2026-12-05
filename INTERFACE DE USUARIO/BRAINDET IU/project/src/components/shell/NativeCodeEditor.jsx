import React,{useEffect,useState,useRef} from "react";
import EditorTerminal from "./EditorTerminal.jsx";
import ProjectExplorer from "./ProjectExplorer.jsx";
const btn={border:"1px solid var(--edge)",borderRadius:7,padding:"6px 10px",background:"var(--chip)",color:"var(--text)"};
const input={...btn,width:"100%"};
export default function NativeCodeEditor({kernel,onClose}){
 const [entries,setEntries]=useState([]),[root,setRoot]=useState(""),[revision,setRevision]=useState(0),[filter,setFilter]=useState(""),[doc,setDoc]=useState(null);
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [first,setFirst]=useState(1),[last,setLast]=useState(1),[replacement,setReplacement]=useState("");
 const [instruction,setInstruction]=useState(""),[audit,setAudit]=useState(null),[preview,setPreview]=useState(null),[saved,setSaved]=useState("");
 const [tabs,setTabs]=useState([]),[terminalOpen,setTerminalOpen]=useState(true);
 const drafts=useRef(new Map()),locked=useRef(false);
 async function call(op,args={},apply=()=>{}){
   if(locked.current)return;
   locked.current=true;setBusy(true);setError("");
   try{const r=await kernel.call("code_editor",op,args);if(!r?.ok)throw Error(r?.error||"EDITOR_UNAVAILABLE");apply(r);}
   catch(e){setError(String(e.message||e));}
   finally{locked.current=false;setBusy(false);}
 }
 function refresh(){call("list",{},r=>{setEntries(Array.isArray(r.entries)?r.entries:[]);setRoot(r.root||"");setReady(r.native_ready===true);setRevision(x=>x+1);});}
 useEffect(()=>{refresh();},[kernel.call,kernel.bridge]);
 function chooseRange(d,a,z){
   const all=d.text.split("\n");if(all.at(-1)==="")all.pop();
   setFirst(a);setLast(z);setReplacement(all.slice(a-1,z).map((x,i)=>x.replace(/\r$/,"")+((z<all.length||i<z-a||d.text.endsWith("\n"))?"\n":"")).join(""));
   setPreview(null);setAudit(null);setSaved("");
 }
 function open(path){
   if(doc?.path===path)return;
   if(doc)drafts.current.set(doc.path,{sha:doc.sha,first,last,replacement,instruction,audit,preview,saved});
   call("open",{name:path},r=>{setDoc(r);setReady(r.native_ready);setTabs(old=>old.includes(path)?old:[...old,path]);
     const cached=drafts.current.get(path);
     if(cached&&cached.sha===r.sha){setFirst(cached.first);setLast(cached.last);setReplacement(cached.replacement);setInstruction(cached.instruction);setAudit(cached.audit);setPreview(cached.preview);setSaved(cached.saved);}
     else chooseRange(r,1,Math.min(40,r.lines));
   });
 }
 const args=()=>({name:doc.path,sha:doc.sha,first:Number(first),last:Number(last)});
 function model(mode){call("suggest",{...args(),instruction,mode},r=>{setAudit(r);if(mode==="propose"){setReplacement(r.replacement);setPreview(null);setSaved("");}});}
 function verify(){call("preview",{...args(),replacement},r=>{setPreview(r);setSaved("");});}
 return <div role="dialog" aria-label="Editor de código BRAINNET" style={{height:"100%",minHeight:0,display:"flex",flexDirection:"column",gap:10,padding:18,background:"var(--surface,#161b25)",color:"var(--text)",border:"1px solid var(--edge)",borderRadius:15,boxShadow:"0 12px 60px #0009"}}>
 <header style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><strong>Editor BRAINNET · Rust</strong><div style={{display:"flex",gap:6}}><button style={btn} onClick={()=>setTerminalOpen(x=>!x)}>{terminalOpen?"Ocultar terminal":"Mostrar terminal"}</button><button style={btn} onClick={onClose}>Voltar ao chat</button></div></header>
 <small>{ready?"Motor nativo disponível":"Compile o motor Rust para habilitar prévia e rascunhos."} · Fontes da instalação local · Propostas salvas como rascunhos.</small>
 {error&&<p role="alert">{error} <button style={btn} disabled={busy} onClick={refresh}>Tentar novamente</button></p>}
 <div style={{display:"grid",gridTemplateColumns:"minmax(150px,24%) minmax(0,1fr)",gap:12,flex:1,minHeight:0}}>
 <aside style={{overflowY:"auto",borderRight:"1px solid var(--edge)",paddingRight:8}}>
 <div style={{display:"flex",alignItems:"center",justifyContent:"space-between"}}><strong>EXPLORADOR</strong><button type="button" style={btn} disabled={busy} onClick={refresh}>↻</button></div>
 <input style={input} placeholder="Filtrar arquivos abertos na árvore..." aria-label="Filtrar arquivos" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <ProjectExplorer key={revision} kernel={kernel} root={root} entries={entries} filter={filter} onOpen={open} disabled={busy}/>
 </aside>
 <section style={{overflowY:"auto",minHeight:0}}>
 <nav aria-label="Abas de código" style={{display:"flex",gap:4,overflowX:"auto",marginBottom:8}}>{tabs.map(path=><button key={path} style={{...btn,borderColor:doc?.path===path?"var(--cyan)":"var(--edge)",whiteSpace:"nowrap"}} disabled={busy} title={path} onClick={()=>open(path)}>{path.split("/").at(-1)}</button>)}</nav>
 {!doc?<p>Selecione um módulo para inspecionar e editar um trecho.</p>:<>
 <strong>{doc.path}</strong><small style={{display:"block"}}>{doc.lines} linhas · SHA-256 {doc.sha.slice(0,16)}</small>
 <select style={input} disabled={busy} aria-label="Símbolo Python" value="" onChange={e=>{const symbol=doc.symbols[Number(e.target.value)];if(symbol)chooseRange(doc,symbol.first,symbol.last);}}>
 <option value="">Selecionar função ou classe</option>{doc.symbols.map((s,i)=><option value={i} key={i}>{s.name} · {s.first}–{s.last}</option>)}</select>
 <div style={{display:"flex",gap:6,alignItems:"center",margin:"8px 0"}}>
 <label>De <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={first} onChange={e=>{setFirst(e.target.value);setPreview(null);setSaved("");}}/></label>
 <label>até <input style={{...btn,width:85}} disabled={busy} type="number" min="1" max={doc.lines} value={last} onChange={e=>{setLast(e.target.value);setPreview(null);setSaved("");}}/></label>
 <button style={btn} disabled={busy||!Number.isInteger(+first)||!Number.isInteger(+last)||+first<1||+last<+first||+last>doc.lines} onClick={()=>chooseRange(doc,+first,+last)}>Carregar trecho</button></div>
 <label>Trecho editável<textarea style={{...input,fontFamily:"monospace",fontSize:13,resize:"vertical"}} rows={12} spellCheck={false} disabled={busy} value={replacement} onChange={e=>{setReplacement(e.target.value);setPreview(null);setSaved("");}}/></label>
 <label>Instrução ao modelo local<textarea style={input} rows={3} maxLength={700} disabled={busy} value={instruction} onChange={e=>setInstruction(e.target.value)} placeholder="Identifique um erro de lógica e proponha uma correção mínima."/></label>
 <div style={{display:"flex",flexWrap:"wrap",gap:7}}>
 <button style={btn} disabled={busy||!instruction.trim()} onClick={()=>model("audit")}>Auditar com modelo local</button>
 <button style={btn} disabled={busy||!instruction.trim()} onClick={()=>model("propose")}>Propor alteração</button>
 <button style={btn} disabled={busy||!ready} onClick={verify}>Validar prévia em Rust</button>
 </div>
 {busy&&<p role="status">Processando operação local...</p>}
 {audit&&<div><h4>Análise não verificada</h4><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{audit.analysis}</p><small>{audit.model} · {Math.round(audit.elapsed_ms)} ms · {audit.output_tokens??"—"} tokens</small></div>}
 {preview&&<div><h4>Diferenças · {preview.syntax}</h4><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:12}}>{preview.diff}</pre><small>Rust · {preview.elapsed_ms} ms · prévia, não teste funcional</small><div><button style={btn} disabled={busy||preview.syntax==="AST_INVALID"} onClick={()=>call("save_draft",{...args(),replacement,candidate_sha:preview.candidate_sha},r=>setSaved(r.draft_id))}>Salvar rascunho para revisão</button></div></div>}
 {saved&&<p role="status">Rascunho {saved} salvo. Fonte original intacta.</p>}
 </>}
 </section></div><div style={{display:terminalOpen?"flex":"none",flex:"0 0 25%",minHeight:135,maxHeight:280}}><EditorTerminal kernel={kernel} onRefresh={refresh}/></div></div>;
}
