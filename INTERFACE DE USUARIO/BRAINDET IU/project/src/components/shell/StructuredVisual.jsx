import React,{useId,useState} from 'react';
import {validVisual,desktopBounds} from './visualSchema.mjs';
import Simulation from './Simulation';
import VisualScene from './VisualScene';

const short=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;
const fmt=v=>v.toLocaleString('pt-BR',{maximumFractionDigits:4});

function Bars({data}){
 const max=Math.max(1,...data.data.map(x=>x.value));
 return <div className="bn-visual-bars">{data.data.map((row,i)=><div key={i} className="bn-visual-bar-row">
   <div className="bn-visual-label"><span>{row.label}</span><strong>{fmt(row.value)} {data.unit}</strong></div>
   <div className="bn-visual-track"><div style={{width:(row.value/max*100)+'%'}}/></div>
 </div>)}</div>;
}

function LineChart({data}){
 const [selected,setSelected]=useState(null);
 const values=data.data.filter(r=>r.value!==null).map(r=>r.value);
 let lo=Math.min(0,...values),hi=Math.max(0,...values);
 if(hi===lo)hi=lo+1;
 const x=i=>65+i*610/(data.data.length-1),y=v=>22+(hi-v)*230/(hi-lo);
 const segments=[];let part=[];
 data.data.forEach((r,i)=>{if(r.value===null){if(part.length)segments.push(part);part=[];}else part.push([x(i),y(r.value)]);});if(part.length)segments.push(part);
 const step=Math.ceil(data.data.length/10);
 return <><svg viewBox="0 0 720 300" role="img" aria-label={data.title} className="bn-visual-svg">
 {Array.from({length:5},(_,i)=>lo+(hi-lo)*i/4).map((v,i)=><g key={i}><line x1="65" y1={y(v)} x2="675" y2={y(v)} stroke="currentColor" strokeOpacity=".15"/><text x="58" y={y(v)+4} textAnchor="end" fontSize="10" fill="currentColor">{Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:2}).format(v)}</text></g>)}
 <line x1="65" y1={y(0)} x2="675" y2={y(0)} stroke="currentColor" strokeOpacity=".5"/>
 {segments.map((p,i)=><polyline key={i} points={p.map(q=>q.join(',')).join(' ')} fill="none" stroke="var(--cyan)" strokeWidth="3" strokeLinejoin="round"/>)}
 {data.data.map((r,i)=><g key={i}>{r.value!==null&&<circle cx={x(i)} cy={y(r.value)} r={selected===i?6:3.5} fill="var(--cyan)"><title>{r.label}: {fmt(r.value)} {data.unit}</title></circle>}
 {(i%step===0||i===data.data.length-1)&&<text x={x(i)} y="273" fontSize="10" textAnchor="middle" fill="currentColor">{short(r.label,12)}</text>}</g>)}
 </svg><label className="bn-visual-toggle">Consultar ponto <select value={selected??''} onChange={e=>setSelected(e.target.value===''?null:Number(e.target.value))}><option value="">Selecione</option>{data.data.map((r,i)=><option key={i} value={i}>{r.label}</option>)}</select></label>
 {selected!==null&&<div>{data.data[selected].label}: {data.data[selected].value===null?'sem dado publicado':fmt(data.data[selected].value)+' '+data.unit}</div>}
 <small>Unidade: {data.unit}{data.source?' · '+data.source:''}. Lacunas não são interpoladas.</small></>;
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
 const [selected,setSelected]=useState(null);
 const [system,setSystem]=useState(false);
 const palette=['#487fc1','#a56ac5','#07968a','#c27a35','#6e8b43'];
 const isSystem=win=>/^(explorer|textinputhost)\.exe$/i.test(win.label)&&!win.focused;
 const entries=data.windows.map((win,i)=>({win,i})).filter(({win})=>system||!isSystem(win));
 const uid=useId().replace(/:/g,'');
 const [x,y,w,h]=desktopBounds(data.monitors);
 const scale=Math.min(700/w,330/h);
 const vx=n=>(n-x)*scale+15,vy=n=>(n-y)*scale+25;
 const box=r=>({x:vx(r[0]),y:vy(r[1]),width:(r[2]-r[0])*scale,height:(r[3]-r[1])*scale});
 return <>
   <label className="bn-visual-toggle"><input type="checkbox" checked={showWindows} onChange={e=>setShowWindows(e.target.checked)}/> Mostrar contornos das janelas</label><label className="bn-visual-toggle"><input type="checkbox" checked={system} onChange={e=>{setSystem(e.target.checked);setSelected(null)}}/> Incluir Explorer e TextInputHost</label>
   <svg className="bn-visual-svg" viewBox={'0 0 '+(w*scale+30)+' '+(h*scale+52)} role="img" aria-label="Geometria dos monitores, não screenshot">
    <defs>{data.monitors.map((m,i)=><clipPath key={i} id={uid+i}><rect {...box(m.rect)}/></clipPath>)}</defs>
    {data.monitors.map((m,i)=><g key={i}><rect {...box(m.rect)} rx="5" fill="#7789a0" fillOpacity=".13" stroke="currentColor" strokeOpacity=".65" strokeWidth="2"/>
      <g clipPath={'url(#'+uid+i+')'}>{showWindows&&entries.slice().reverse().map(({win,i})=><g key={i}>
        <rect {...box(win.rect)} rx="3" fill={palette[i%palette.length]} fillOpacity={selected===i?.25:.07} stroke={palette[i%palette.length]} strokeOpacity={selected===null||selected===i?1:.2} strokeDasharray={win.focused||selected===i?undefined:'4 3'} strokeWidth={selected===i?3:win.focused?2:1}/>
        <title>{win.label}</title>
      </g>)}
      {showWindows&&selected!==null&&data.windows[selected]&&<rect {...box(data.windows[selected].rect)} fill="none" stroke="var(--cyan)" strokeWidth="3"/>}</g>
      <text x={vx(m.rect[0])+5} y={vy(m.rect[1])-5} fontSize="10" fill="currentColor">{m.label.replace(/^.*DISPLAY/,'Monitor ')} · {m.rect[2]-m.rect[0]} × {m.rect[3]-m.rect[1]}</text>
    </g>)}
    {(data.cursors||[]).map(c=><g key={c.id} transform={'translate('+vx(c.position[0])+' '+vy(c.position[1])+')'}>
      <circle r="5" fill={c.id==='agent_0'?'#00bcd4':'#e5a54b'} stroke="#222" strokeWidth="1.2"/>
      <text x="8" y="-6" fontSize="10" fill="currentColor" stroke="var(--cell)" strokeWidth="2.5" paintOrder="stroke">{c.id==='agent_0'?'BRAINNET (última posição)':'Usuário'}</text>
      <title>{c.id} · {c.position.join(', ')} · {c.status}</title>
    </g>)}
   </svg>
   {showWindows&&<div className="bn-visual-window-list">{entries.map(({win,i})=><button type="button" key={i} aria-pressed={selected===i} onClick={()=>setSelected(v=>v===i?null:i)} style={{borderLeft:'4px solid '+palette[i%palette.length]}}>{win.label}{win.focused?' · foco':''}</button>)}</div>}{showWindows&&selected!==null&&<small>{data.windows[selected].label} · [{data.windows[selected].rect.join(', ')}]</small>}
   <small>Inventário: {data.inventory_state||'UNKNOWN'}. Contornos de janelas no inventário; não representam conteúdo nem oclusão real. Dados armazenados correspondem ao instante da solicitação.</small>
 </>;
}

export default function StructuredVisual({data}){
 if(!validVisual(data))return <small>Representação visual indisponível; consulte o texto da resposta.</small>;
 return <figure className="bn-structured-visual">
  <figcaption>{data.title}</figcaption>
  {data.type==='scene'?<VisualScene data={data}/>:data.type==='simulation'?<Simulation data={data}/>:data.type==='bar_chart'?<Bars data={data}/>:data.type==='line_chart'?<LineChart data={data}/>:data.type==='diagram'?<Diagram data={data}/>:<Desktop data={data}/>}
 </figure>;
}
