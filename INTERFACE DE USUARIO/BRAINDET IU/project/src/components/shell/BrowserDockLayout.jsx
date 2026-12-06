import React,{useRef,useState} from 'react';
import {dockDrag} from './dockGeometry.mjs';

// Shared layout; native browser bounds must not intersect the HTML dock.
export default function BrowserDockLayout({mode,width,onMode,onWidth,main,chat,localPage=false,notes=false}){
 const root=useRef(null),drag=useRef(null);
 const [preview,setPreview]=useState(null);
 const apply=e=>{
   if(drag.current?.id!==e.pointerId)return;
   const b=drag.current.bounds;
   setPreview(Math.max(0,Math.min(b.width,e.clientX-b.left)));
 };
 const end=(e,commit)=>{
   const d=drag.current;
   if(d?.id!==e.pointerId)return;
   drag.current=null;setPreview(null);
   if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
   if(!commit||Math.abs(e.clientX-d.start)<4)return;
   const next=dockDrag(d.bounds,e.clientX);
   if(next.mode==='split')onWidth(next.width);
   onMode(next.mode);
 };
 const overlay=mode==='compact'&&localPage;
 const nativePeek=mode==='compact'&&!localPage;
 return <div ref={root} className={'bn-browser-workspace bn-dock-'+mode+(overlay?' bn-dock-local-overlay':'')+(notes?' bn-notes-dock':'')}>
   <div className="bn-browser-main">{main}</div>
   {mode!=='hidden'&&!nativePeek&&<div className="bn-dock-divider" role="separator" aria-label="Redimensionar painel de conversa" aria-orientation="vertical" aria-valuemin={0} aria-valuemax={62} aria-valuenow={mode==='compact'?0:width} tabIndex={0}
     onPointerDown={e=>{if(e.button!==0||!root.current)return;e.preventDefault();drag.current={id:e.pointerId,start:e.clientX,bounds:root.current.getBoundingClientRect()};e.currentTarget.setPointerCapture(e.pointerId);}}
     onPointerMove={apply} onPointerUp={e=>end(e,true)} onPointerCancel={e=>end(e,false)} onLostPointerCapture={()=>{drag.current=null;setPreview(null);}}
     onKeyDown={e=>{if(e.key==='End'){e.preventDefault();onMode('compact');}else if(e.key==='Home'){e.preventDefault();onWidth(39);onMode('split');}else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();const w=(mode==='compact'?20:width)+(e.key==='ArrowLeft'?5:-5);if(w<20)onMode('compact');else{onWidth(Math.min(62,w));onMode('split');}}}}><span/></div>}
   {preview!==null&&<div className="bn-dock-drag-preview" style={{left:preview}} aria-hidden="true"/>}
   <aside hidden={mode==='hidden'||nativePeek} className="bn-browser-chat-dock" style={{'--bn-dock-width':width+'%'}}>
     <div className="bn-browser-dock-tools"><span>{mode==='compact'?'BRAINNET · últimas 2 mensagens':notes?'Conversa e notas':'Conversa e navegação'}</span>
       <div><button type="button" title={mode==='compact'?'Expandir conversa':'Recolher conversa'} aria-label={mode==='compact'?'Expandir conversa':'Recolher conversa'} onClick={()=>onMode(mode==='compact'?'split':'compact')}>{mode==='compact'?'↔':'−'}</button><button type="button" aria-label="Ocultar painel de conversa" onClick={()=>onMode('hidden')}>×</button></div>
     </div>
     <div className="bn-browser-dock-content">{chat}</div>
   </aside>
 </div>;
}
