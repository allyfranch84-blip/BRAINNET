import React,{useState} from "react";
export default function ProjectExplorer({kernel,root,entries,filter,onOpen,disabled,revision,activePath}){
 const [expanded,setExpanded]=useState({}),[children,setChildren]=useState({}),[errors,setErrors]=useState({});
 async function toggle(row){
  if(expanded[row.path]){setExpanded(old=>({...old,[row.path]:false}));return;}
  setExpanded(old=>({...old,[row.path]:true}));
  try{
   const r=await kernel.call("code_editor","list_dir",{name:row.path});
   if(!r?.ok||!Array.isArray(r.entries))throw Error(r?.error||"Pasta indisponível");
   setChildren(old=>({...old,[row.path]:r.entries}));setErrors(old=>({...old,[row.path]:null}));
  }catch(e){setErrors(old=>({...old,[row.path]:String(e.message||e)}));}
 }
 const render=(rows,depth)=>rows.filter(r=>r.kind==="folder"||r.path.toLowerCase().includes(filter.toLowerCase())).map(r=><React.Fragment key={r.path}>
 <button type="button" className="bn-ed-tree-row" data-active={activePath===r.path} aria-current={activePath===r.path?"page":undefined} aria-expanded={r.kind==="folder"?!!expanded[r.path]:undefined} disabled={disabled} title={r.path} onClick={()=>r.kind==="folder"?toggle(r):onOpen(r.path)} style={{paddingInlineStart:depth*14+8}}>
 <span className="bn-ed-tree-arrow" aria-hidden="true">{r.kind==="folder"?(expanded[r.path]?"⌄":"›"):""}</span><span className="bn-ed-tree-icon" data-folder={r.kind==="folder"} aria-hidden="true">{r.kind==="folder"?"▰":r.name.split(".").at(-1).slice(0,4)}</span><span className="bn-ed-tree-name">{r.name}</span></button>
 {r.kind==="folder"&&expanded[r.path]&&(errors[r.path]?<small role="alert">{errors[r.path]}</small>:children[r.path]?render(children[r.path],depth+1):<small>Carregando…</small>)}</React.Fragment>);
 return <div><div className="bn-ed-root" title={root}>{root||"BRAINNET"}</div>{render(entries,0)}{filter&&<small className="bn-ed-filter-hint">Filtro dos arquivos carregados. Expanda pastas para consultar seus arquivos.</small>}</div>;
}
