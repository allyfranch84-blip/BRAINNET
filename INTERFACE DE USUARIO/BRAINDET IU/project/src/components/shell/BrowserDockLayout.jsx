import React,{useRef} from 'react';
import {dockDrag} from './dockGeometry.mjs';

// Shared layout; native browser bounds must not intersect the HTML dock.
export default function BrowserDockLayout({mode,width,onMode,onWidth,main,chat,localPage=false}){
 const root=useRef(null),drag=useRef(null);
 const apply=e=>{
   const b=root.current?.getBoundingClientRect();
   if(!b)return;
   const next=dockDrag(b,e.clientX);
   if(next.mode==='split')onWidth(next.width);
   onMode(next.mode);
 };
 const end=e=>{
   if(drag.current!==e.pointerId)return;
   drag.current=null;
   if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
 };
 const overlay=mode==='compact'&&localPage;
 return <div ref={root} className={'bn-browser-workspace bn-dock-'+mode+(overlay?' bn-dock-local-overlay':'')}>
   <div className="bn-browser-main">{main}</div>
   {mode!=='hidden'&&<div className="bn-dock-divider" role="separator" aria-label="Redimensionar painel de conversa" aria-orientation="vertical" aria-valuemin={0} aria-valuemax={62} aria-valuenow={mode==='compact'?0:width} tabIndex={0}
     onPointerDown={e=>{if(e.button!==0)return;e.preventDefault();drag.current=e.pointerId;e.currentTarget.setPointerCapture(e.pointerId);}}
     onPointerMove={e=>{if(drag.current===e.pointerId)apply(e);}} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={()=>{drag.current=null;}}
     onKeyDown={e=>{if(e.key==='End'){e.preventDefault();onMode('compact');}else if(e.key==='Home'){e.preventDefault();onWidth(39);onMode('split');}else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();const w=(mode==='compact'?20:width)+(e.key==='ArrowLeft'?5:-5);if(w<20)onMode('compact');else{onWidth(Math.min(62,w));onMode('split');}}}}><span/></div>}
   <aside hidden={mode==='hidden'} className="bn-browser-chat-dock" style={{'--bn-dock-width':width+'%'}}>
     <div className="bn-browser-dock-tools"><span>{mode==='compact'?'BRAINNET · últimas 2 mensagens':'Conversa e navegação'}</span>
       <div><button type="button" title={mode==='compact'?'Expandir conversa':'Recolher conversa'} aria-label={mode==='compact'?'Expandir conversa':'Recolher conversa'} onClick={()=>onMode(mode==='compact'?'split':'compact')}>{mode==='compact'?'↔':'−'}</button><button type="button" aria-label="Ocultar painel de conversa" onClick={()=>onMode('hidden')}>×</button></div>
     </div>
     <div className="bn-browser-dock-content">{chat}</div>
   </aside>
 </div>;
}
