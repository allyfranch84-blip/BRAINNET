import React,{useId,useState} from 'react';
import {validVisual,desktopBounds} from './visualSchema.mjs';

const short=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;
const fmt=v=>v.toLocaleString('pt-BR',{maximumFractionDigits:4});

function Bars({data}){
 const max=Math.max(1,...data.data.map(x=>x.value));
 return <div className="bn-visual-bars">{data.data.map((row,i)=><div key={i} className="bn-visual-bar-row">
   <div className="bn-visual-label"><span>{row.label}</span><strong>{fmt(row.value)} {data.unit}</strong></div>
   <div className="bn-visual-track"><div style={{width:(row.value/max*100)+'%'}}/></div>
 </div>)}</div>;
}

function Diagram({data}){
 const id=useId().replace(/:/g,'');
 const pos=new Map(data.nodes.map((n,i)=>[n.id,25+i*66]));
 const height=data.nodes.length*66+14;
 return <svg viewBox={'0 0 480 '+height} role="img" aria-label={data.title} className="bn-visual-svg">
   <defs><marker id={id} markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7 Z" fill="currentColor"/></marker></defs>
   {data.edges.map((e,i)=>{const y=pos.get(e.from),z=pos.get(e.to),lane=365+(i%8)*12;
      return <path key={i} d={'M340 '+(y+20)+' H'+lane+' V'+(z+20)+' H342'} fill="none" stroke="currentColor" strokeOpacity=".7" strokeWidth="1.5" markerEnd={'url(#'+id+')'}/>;})}
   {data.nodes.map(n=><g key={n.id}><rect x="12" y={pos.get(n.id)} width="328" height="40" rx="7" fill="var(--cell)" stroke="var(--edge)"/>
      <text x="176" y={pos.get(n.id)+24} fontSize="13" fill="currentColor" textAnchor="middle">{short(n.label,41)}<title>{n.label}</title></text></g>)}
 </svg>;
}

function Desktop({data}){
 const [showWindows,setShowWindows]=useState(true);
 const uid=useId().replace(/:/g,'');
 const [x,y,w,h]=desktopBounds(data.monitors);
 const scale=Math.min(700/w,330/h);
 const vx=n=>(n-x)*scale+15,vy=n=>(n-y)*scale+25;
 const box=r=>({x:vx(r[0]),y:vy(r[1]),width:(r[2]-r[0])*scale,height:(r[3]-r[1])*scale});
 return <>
   <label className="bn-visual-toggle"><input type="checkbox" checked={showWindows} onChange={e=>setShowWindows(e.target.checked)}/> Mostrar contornos das janelas</label>
   <svg className="bn-visual-svg" viewBox={'0 0 '+(w*scale+30)+' '+(h*scale+52)} role="img" aria-label="Geometria dos monitores, não screenshot">
    <defs>{data.monitors.map((m,i)=><clipPath key={i} id={uid+i}><rect {...box(m.rect)}/></clipPath>)}</defs>
    {data.monitors.map((m,i)=><g key={i}><rect {...box(m.rect)} rx="3" fill="var(--cell)" stroke="currentColor" strokeOpacity=".8"/>
      <g clipPath={'url(#'+uid+i+')'}>{showWindows&&data.windows.map((win,j)=><g key={j}>
        <rect {...box(win.rect)} fill="none" stroke={win.focused?'var(--cyan)':'currentColor'} strokeOpacity={win.focused?1:.38} strokeDasharray={win.focused?undefined:'4 3'} strokeWidth={win.focused?2:1}/>
        <title>{win.label}</title>
      </g>)}</g>
      <text x={vx(m.rect[0])+5} y={vy(m.rect[1])-5} fontSize="10" fill="currentColor">{m.label.replace(/^.*DISPLAY/,'Monitor ')}</text>
    </g>)}
   </svg>
   {showWindows&&<div className="bn-visual-window-list">{data.windows.map((win,i)=><span key={i}>{win.label}{win.focused?' · foco':''}</span>)}</div>}
   <small>Inventário: {data.inventory_state||'UNKNOWN'}. Contornos de janelas no inventário; não representam conteúdo nem oclusão real. Dados armazenados correspondem ao instante da solicitação.</small>
 </>;
}

export default function StructuredVisual({data}){
 if(!validVisual(data))return <small>Representação visual indisponível; consulte o texto da resposta.</small>;
 return <figure className="bn-structured-visual">
  <figcaption>{data.title}</figcaption>
  {data.type==='bar_chart'?<Bars data={data}/>:data.type==='diagram'?<Diagram data={data}/>:<Desktop data={data}/>}
 </figure>;
}
