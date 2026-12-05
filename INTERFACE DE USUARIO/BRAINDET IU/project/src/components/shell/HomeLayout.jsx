import React,{useState,useEffect,useRef,useCallback} from "react";
import {orderedIds,moveTile,validLayout} from "./homeLayout.mjs";
const KEY="bn.home.layout.v1";
export function useHomeLayout(kernel){
 const [layout,setLayout]=useState({}),[ready,setReady]=useState(false),[notice,setNotice]=useState("");
 const current=useRef({}),jobs=useRef(Promise.resolve());
 useEffect(()=>{
  let live=true;
  async function load(){
   let fallback={};try{fallback=validLayout(JSON.parse(localStorage.getItem(KEY)||"{}"));}catch{}
   let value=fallback;
   try{
    if(kernel.bridge==="pywebview"){const r=await kernel.call("home_layout");if(!r?.ok)throw Error("Armazenamento local indisponível");value=validLayout(r.layout);}
   }catch{if(live)setNotice("Usando armazenamento da interface; persistência entre reinícios não confirmada.");}
   if(live){current.current=value;setLayout(value);setReady(true);}
  }
  load();return()=>{live=false;};
 },[kernel.call,kernel.bridge]);
 const save=useCallback(next=>{
  current.current=next;setLayout(next);try{localStorage.setItem(KEY,JSON.stringify(next));}catch{}
  if(kernel.bridge==="pywebview"){
   jobs.current=jobs.current.catch(()=>{}).then(async()=>{
    const r=await kernel.call("home_layout",next);
    if(!r?.ok)throw Error("Falha ao salvar organização");
    setNotice("");
   }).catch(()=>setNotice("Organização alterada, mas não foi possível confirmar o salvamento permanente."));
  }
 },[kernel.call,kernel.bridge]);
 const change=useCallback((section,available,source,target)=>{
  const order=orderedIds(current.current[section],available),next=moveTile(order,source,target);
  if(next!==order)save({...current.current,[section]:next});
 },[save]);
 const reset=useCallback(()=>save({}),[save]);
 return {layout,ready,notice,change,reset};
}
// A Context.Provider creates no DOM element. The original motion.div remains
// the direct grid item; no new wrapper, transform, transition or layout animation.
export const TileDragContext=React.createContext(null);
export function SortableHomeGrid({items,section,layout,ready,change,editing,gridClass}){
 const [dragged,setDragged]=useState(null),[over,setOver]=useState(null);
 const dragRef=useRef(null),suppress=useRef(0);
 const ids=items.map(x=>x.id),order=orderedIds(layout?.[section],ids);
 const byId=new Map(items.map(x=>[x.id,x]));
 const clear=()=>{dragRef.current=null;setDragged(null);setOver(null);suppress.current=Date.now()+300;};
 const move=(a,b)=>{if(a&&b&&a!==b)change(section,ids,a,b);};
 return <div className={gridClass} style={{perspective:1400}} aria-label={"Blocos "+section}>
 {order.map((id,i)=>{
  const item=byId.get(id);
  const events={
   draggable:!!ready,"data-home-tile":id,
   onDragStart:e=>{if(!ready||e.target?.closest?.("button")){e.preventDefault();return;}dragRef.current=id;setDragged(id);e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("application/x-brainnet-home-tile",id);},
   onDragOver:e=>{if(dragRef.current&&dragRef.current!==id){e.preventDefault();e.dataTransfer.dropEffect="move";setOver(id);}},
   onDragLeave:e=>{if(!(e.relatedTarget instanceof Node)||!e.currentTarget.contains(e.relatedTarget))setOver(old=>old===id?null:old);},
   onDrop:e=>{if(!dragRef.current)return;e.preventDefault();e.stopPropagation();move(dragRef.current,id);clear();},
   onDragEnd:clear,
   onClickCapture:e=>{if(dragRef.current||Date.now()<suppress.current){e.preventDefault();e.stopPropagation();}}
  };
  const controls=editing?<div className="absolute right-3 bottom-3 z-50 flex gap-1 rounded-lg p-1" style={{background:"var(--bg-b)",border:"1px solid var(--edge)"}}>
    <button type="button" aria-label={"Mover "+item.label+" para antes"} disabled={!ready||i===0} onClick={e=>{e.stopPropagation();move(id,order[i-1]);}} style={{padding:"2px 7px"}}>←</button>
    <button type="button" aria-label={"Mover "+item.label+" para depois"} disabled={!ready||i===order.length-1} onClick={e=>{e.stopPropagation();move(id,order[i+1]);}} style={{padding:"2px 7px"}}>→</button>
   </div>:null;
  return <TileDragContext.Provider key={id} value={{events,controls,style:{outline:over===id?"2px dashed var(--cyan)":undefined,outlineOffset:3,borderRadius:"1.7rem"}}}>{item.node}</TileDragContext.Provider>;
 })}
 </div>;
}
