import React,{useRef,useState} from 'react';
import {notesDockWidth} from './notesDockGeometry.mjs';

// Same handle and drag preview as the browser; no remount of note editors.
export default function NotesChatDivider({width,onWidth}){
 const drag=useRef(null);
 const [preview,setPreview]=useState(null);
 const move=e=>{
  const d=drag.current;if(d?.id!==e.pointerId)return;
  const next=notesDockWidth(d.bounds,e.clientX,width);
  setPreview(d.bounds.width*(1-next/100));
 };
 const end=(e,commit)=>{
  const d=drag.current;if(d?.id!==e.pointerId)return;
  drag.current=null;setPreview(null);
  if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
  if(commit&&Math.abs(e.clientX-d.start)>=4)onWidth(notesDockWidth(d.bounds,e.clientX,width));
 };
 return <>
  <div className="bn-dock-divider bn-notes-divider" role="separator" aria-label="Redimensionar conversa das notas" aria-orientation="vertical" aria-valuemin={28} aria-valuemax={60} aria-valuenow={width} tabIndex={0}
   onPointerDown={e=>{if(e.button!==0||!e.currentTarget.parentElement)return;e.preventDefault();drag.current={id:e.pointerId,start:e.clientX,bounds:e.currentTarget.parentElement.getBoundingClientRect()};e.currentTarget.setPointerCapture(e.pointerId);}}
   onPointerMove={move} onPointerUp={e=>end(e,true)} onPointerCancel={e=>end(e,false)} onLostPointerCapture={()=>{drag.current=null;setPreview(null);}}
   onKeyDown={e=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();onWidth(e.key==='Home'?39:e.key==='End'?28:Math.min(60,Math.max(28,width+(e.key==='ArrowLeft'?5:-5))));}}><span/></div>
  {preview!==null&&<div className="bn-dock-drag-preview" style={{left:preview}} aria-hidden="true"/>}
 </>;
}
