import React,{useState} from "react";
export default function ProjectExplorer({kernel,root,entries,filter,onOpen,disabled,revision}){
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
 <button type="button" disabled={disabled} title={r.path} onClick={()=>r.kind==="folder"?toggle(r):onOpen(r.path)} style={{display:"block",width:"100%",textAlign:"left",padding:"4px 4px 4px "+(depth*14+4)+"px",fontSize:12,overflowWrap:"anywhere",background:"transparent",border:"none",color:"inherit"}}>{r.kind==="folder"?(expanded[r.path]?"▾ ":"▸ "):"· "}{r.name}</button>
 {r.kind==="folder"&&expanded[r.path]&&(errors[r.path]?<small role="alert">{errors[r.path]}</small>:children[r.path]?render(children[r.path],depth+1):<small>Carregando...</small>)}
 </React.Fragment>);
 return <div><strong title={root} style={{fontSize:12,overflowWrap:"anywhere"}}>{root||"BRAINNET"}</strong>{render(entries,0)}</div>;
}
