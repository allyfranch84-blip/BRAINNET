import React,{useRef,useState} from 'react';
import {pointIndex,interval,selectionStats,svgPoint} from './chartInteraction.mjs';
const fmt=v=>v.toLocaleString('pt-BR',{maximumFractionDigits:4});
const short=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;
const LEFT=65,RIGHT=675,TOP=22,BOTTOM=252;
export default function InteractiveChart({data}){
 const rows=data.data,n=rows.length,bars=data.type==='bar_chart';
 const [hover,setHover]=useState(null),[selected,setSelected]=useState(null);
 const [range,setRange]=useState(null);
 const drag=useRef(null),keyboardAnchor=useRef(null);
 const values=rows.filter(r=>r.value!==null).map(r=>r.value);
 let lo=Math.min(0,...values),hi=Math.max(0,...values);if(hi===lo)hi=lo+1;
 const cell=(RIGHT-LEFT)/n;
 const x=i=>bars?LEFT+(i+.5)*cell:LEFT+i*(RIGHT-LEFT)/Math.max(1,n-1);
 const y=v=>TOP+(hi-v)*(BOTTOM-TOP)/(hi-lo);
 const index=p=>bars?Math.max(0,Math.min(n-1,Math.floor((p.x-LEFT)/cell))):pointIndex(p.x,n,LEFT,RIGHT);
 const inside=p=>p&&p.x>=LEFT&&p.x<=RIGHT&&p.y>=TOP&&p.y<=BOTTOM;
 const point=e=>svgPoint(e.currentTarget,e.clientX,e.clientY);
 const choose=(a,b)=>{setRange(interval(a,b,n));setSelected(b);};
 const reset=()=>{drag.current=null;keyboardAnchor.current=null;setRange(null);setSelected(null);setHover(null);};
 const down=e=>{
   if(e.button!==0||drag.current)return;
   const p=point(e);if(!inside(p))return;
   const i=index(p);if(i===null)return;
   try{e.currentTarget.setPointerCapture(e.pointerId);}catch{return;}
   drag.current={id:e.pointerId,start:i,previous:range};
   keyboardAnchor.current=null;choose(i,i);setHover(i);e.preventDefault();
   e.currentTarget.focus({preventScroll:true});
 };
 const move=e=>{
   const p=point(e);if(!p)return;
   if(drag.current?.id===e.pointerId){const i=index(p);choose(drag.current.start,i);setHover(i);}
   else if(!drag.current)setHover(inside(p)?index(p):null);
 };
 const up=e=>{
   if(drag.current?.id!==e.pointerId)return;
   const p=point(e);if(p)choose(drag.current.start,index(p));
   drag.current=null;
   if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
 };
 const cancel=e=>{
   if(drag.current?.id===e.pointerId){setRange(drag.current.previous);drag.current=null;setHover(null);setSelected(null);}
 };
 const key=e=>{
   if(e.key==='Escape'){e.preventDefault();reset();return;}
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
   e.preventDefault();const from=selected??hover??0;
   const next=e.key==='Home'?0:e.key==='End'?n-1:Math.max(0,Math.min(n-1,from+(e.key==='ArrowLeft'?-1:1)));
   if(e.shiftKey){if(keyboardAnchor.current===null)keyboardAnchor.current=from;choose(keyboardAnchor.current,next);}
   else{keyboardAnchor.current=null;setRange(null);setSelected(next);}
   setHover(next);
 };
 const focus=hover??selected;
 const stats=range?selectionStats(rows,...range):null;
 const segments=[];let part=[];
 rows.forEach((r,i)=>{if(r.value===null){if(part.length)segments.push(part);part=[];}else part.push([x(i),y(r.value)]);});if(part.length)segments.push(part);
 const step=Math.ceil(n/10);
 const span=range?[Math.max(LEFT,x(range[0])-(bars?cell/2:5)),Math.min(RIGHT,x(range[1])+(bars?cell/2:5))]:null;
 return <>
 <svg viewBox="0 0 720 300" role="group" tabIndex={0} aria-label={data.title+' — use as setas para consultar e Shift mais setas para selecionar'} className="bn-visual-svg"
   style={{touchAction:'none',userSelect:'none',cursor:'crosshair'}}
   onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={cancel} onLostPointerCapture={cancel}
   onPointerLeave={()=>{if(!drag.current)setHover(null);}} onKeyDown={key}>
   {Array.from({length:5},(_,i)=>lo+(hi-lo)*i/4).map((v,i)=><g key={i}><line x1={LEFT} y1={y(v)} x2={RIGHT} y2={y(v)} stroke="currentColor" strokeOpacity=".15"/><text x="58" y={y(v)+4} textAnchor="end" fontSize="10" fill="currentColor">{Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:2}).format(v)}</text></g>)}
   <line x1={LEFT} y1={y(0)} x2={RIGHT} y2={y(0)} stroke="currentColor" strokeOpacity=".5"/>
   {span&&<rect x={span[0]} y={TOP} width={Math.max(2,span[1]-span[0])} height={BOTTOM-TOP} fill="var(--cyan)" fillOpacity=".16" stroke="var(--cyan)" strokeOpacity=".6"/>}
   {!bars&&segments.map((p,i)=><polyline key={i} points={p.map(q=>q.join(',')).join(' ')} fill="none" stroke="var(--cyan)" strokeWidth="3" strokeLinejoin="round"/>)}
   {rows.map((r,i)=><g key={i}>
     {r.value!==null&&(bars?<rect x={x(i)-cell*.33} y={y(r.value)} width={cell*.66} height={Math.max(1,y(0)-y(r.value))} rx="3" fill="var(--cyan)" opacity={focus===i?1:.72}/>:<circle cx={x(i)} cy={y(r.value)} r={focus===i?6:3.5} fill="var(--cyan)"/>)}
     {(i%step===0||i===n-1)&&<text x={x(i)} y="273" fontSize="10" textAnchor="middle" fill="currentColor">{short(r.label,12)}</text>}
   </g>)}
   <rect x={LEFT} y={TOP} width={RIGHT-LEFT} height={BOTTOM-TOP} fill="transparent"/>
   {focus!==null&&<g pointerEvents="none">
     <line x1={x(focus)} x2={x(focus)} y1={TOP} y2={BOTTOM} stroke="currentColor" strokeOpacity=".65" strokeDasharray="3 3"/>
     <rect x={Math.max(LEFT,Math.min(RIGHT-158,x(focus)+8))} y="27" width="158" height="40" rx="5" fill="#172234" stroke="#72859e"/>
     <text x={Math.max(LEFT,Math.min(RIGHT-158,x(focus)+8))+8} y="42" fontSize="11" fill="#fff">{short(rows[focus].label,24)}</text>
     <text x={Math.max(LEFT,Math.min(RIGHT-158,x(focus)+8))+8} y="58" fontSize="11" fill="#fff">{rows[focus].value===null?'Sem dado publicado':short(fmt(rows[focus].value)+' '+data.unit,25)}</text>
   </g>}
 </svg>
 <small>Passe o mouse para inspecionar; arraste para selecionar um intervalo. Shift + setas amplia a seleção.</small>
 <div style={{display:'flex',gap:8,flexWrap:'wrap',alignItems:'center'}}>
   <label className="bn-visual-toggle">Consultar ponto <select value={selected??''} onChange={e=>{keyboardAnchor.current=null;setRange(null);setHover(null);setSelected(e.target.value===''?null:Number(e.target.value));}}><option value="">Selecione</option>{rows.map((r,i)=><option key={i} value={i}>{r.label}</option>)}</select></label>
   <button type="button" onClick={reset} disabled={range===null&&selected===null&&hover===null}>Limpar seleção</button>
 </div>
 {focus!==null&&<div aria-live="polite">{rows[focus].label}: {rows[focus].value===null?'sem dado publicado':fmt(rows[focus].value)+' '+data.unit}</div>}
 {stats&&<div aria-live="polite" style={{padding:10,border:'1px solid var(--edge)',borderRadius:8,marginTop:6}}>
   <strong>{rows[range[0]].label} — {rows[range[1]].label}</strong>
   <div>{stats.count} pontos válidos · {stats.missing} lacunas</div>
   {stats.count>0&&<div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:6,marginTop:6}}>
     {[['Média aritmética',stats.mean],['Mínimo',stats.min],['Máximo',stats.max],['Diferença final − inicial',stats.delta]].map(([label,v])=><div key={label}><small>{label}</small><div><strong>{v===null?'—':fmt(v)+' '+(label==='Diferença final − inicial'&&data.unit==='%'?'p.p.':data.unit)}</strong></div></div>)}
   </div>}
 </div>}
 <small>Unidade: {data.unit}{data.source?' · '+data.source:''}. Lacunas não são interpoladas.</small>
 </>;
}
