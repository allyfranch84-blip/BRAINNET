import React,{useId,useState} from 'react';
import {validVisual,desktopBounds} from './visualSchema.mjs';
import Simulation from './Simulation';
import VisualScene from './VisualScene';
import InteractiveChart from './InteractiveChart';

const short=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;

function Diagram({data}){
 const id=useId().replace(/:/g,'');
 const nodes=data.nodes, edges=data.edges;
 const indegree=new Map(nodes.map(n=>[n.id,0]));
 const levels=new Map(nodes.map(n=>[n.id,0]));
 for(const e of edges)indegree.set(e.to,indegree.get(e.to)+1);
 const queue=nodes.filter(n=>indegree.get(n.id)===0).map(n=>n.id);
 let visited=0;
 for(let i=0;i<queue.length;i++){
   const from=queue[i];visited++;
   for(const e of edges.filter(e=>e.from===from)){
     levels.set(e.to,Math.max(levels.get(e.to),levels.get(from)+1));
     indegree.set(e.to,indegree.get(e.to)-1);
     if(indegree.get(e.to)===0)queue.push(e.to);
   }
 }
 // Preserve the supplied graph. Cycles get a circular layout rather than
 // silently removing edges or implying a sequential chain.
 const cyclic=visited!==nodes.length;
 const positions=new Map();
 const width=600;
 let height;
 if(cyclic){
   height=Math.max(440,nodes.length*66);
   nodes.forEach((n,i)=>{const angle=2*Math.PI*i/nodes.length-Math.PI/2;
     positions.set(n.id,{x:width/2+205*Math.cos(angle),y:height/2+(height/2-60)*Math.sin(angle)});});
 }else{
   const rows=new Map();
   for(const n of nodes){const level=levels.get(n.id);if(!rows.has(level))rows.set(level,[]);rows.get(level).push(n);}
   const rowCount=Math.max(...levels.values())+1;
   const maxCols=Math.max(...[...rows.values()].map(row=>row.length));
   height=rowCount*116+30;
   for(const [level,row] of rows)row.forEach((n,i)=>positions.set(n.id,{x:width*(i+1)/(row.length+1),y:65+level*116}));
   // Dense siblings use the vertical fallback, preserving all links.
   if(maxCols>3){
     height=nodes.length*80+30;
     nodes.forEach((n,i)=>positions.set(n.id,{x:width/2,y:55+80*i}));
   }
 }
 const boxWidth=Math.min(176,width/(cyclic?3:Math.max(3,...nodes.map(n=>nodes.filter(m=>levels.get(m.id)===levels.get(n.id)).length)))-8);
 const boxHeight=54;
 function wrap(label){
   const chunks=[];
   let line='';
   for(const word of label.split(/\s+/)){
     if(line&&(line+' '+word).length>22){chunks.push(line);line=word;}else line+=(line?' ':'')+word;
   }
   if(line)chunks.push(line);
   return chunks.slice(0,3).map((v,i)=>i===2&&chunks.length>3?short(v,20)+'…':short(v,24));
 }
 const clip=(a,b)=>{
   const dx=b.x-a.x,dy=b.y-a.y;
   const t=Math.min((boxWidth/2+3)/Math.max(Math.abs(dx),.001),(boxHeight/2+3)/Math.max(Math.abs(dy),.001));
   return {x:a.x+dx*t,y:a.y+dy*t};
 };
 return <svg viewBox={'0 0 '+width+' '+height} role="img" aria-label={data.title} className="bn-visual-svg">
   <defs><marker id={id} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="currentColor"/></marker></defs>
   {edges.map((e,i)=>{const a=positions.get(e.from),b=positions.get(e.to),p=clip(a,b),q=clip(b,a);
      return <path key={i} d={'M'+p.x+' '+p.y+' L'+q.x+' '+q.y} fill="none" stroke="currentColor" strokeOpacity=".65" strokeWidth="1.7" markerEnd={'url(#'+id+')'}/>;})}
   {nodes.map((n,i)=>{const {x,y}=positions.get(n.id),lines=wrap(n.label);return <g key={n.id}>
      <rect x={x-boxWidth/2} y={y-boxHeight/2} width={boxWidth} height={boxHeight} rx="11" fill="var(--cell)" stroke={['#548fd1','#269a91','#9a7cce','#c48b4a'][i%4]} strokeWidth="1.6"/>
      <text x={x} y={y-(lines.length-1)*7+4} fontSize="11.5" fontWeight="500" fill="currentColor" textAnchor="middle">{lines.map((line,j)=><tspan key={j} x={x} dy={j?14:0}>{line}</tspan>)}<title>{n.label}</title></text>
   </g>;})}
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

function PixelMap({data}){
 const [mode,setMode]=useState('color');
 const labels={color:'Cor',contrast:'Contraste local',edges:'Contornos',spectrum:'Espectro 2D'};
 const w=mode==='spectrum'?24:data.cols,h=mode==='spectrum'?24:data.rows;
 const n=mode==='color'?6:2,hex=data[mode];
 return <>
   <div className="bn-visual-window-list">{Object.entries(labels).map(([key,label])=>
     <button key={key} type="button" aria-pressed={mode===key} onClick={()=>setMode(key)}>{label}</button>)}</div>
   <svg viewBox={'0 0 '+w+' '+h} className="bn-visual-svg" role="img" aria-label={labels[mode]+' — amostra calculada'} shapeRendering="crispEdges">
     {Array.from({length:w*h},(_,i)=>{const value=hex.slice(i*n,(i+1)*n);
       return <rect key={i} x={i%w} y={Math.floor(i/w)} width="1" height="1" fill={'#'+(n===6?value:value.repeat(3))}/>;})}
   </svg>
   <small>{mode==='spectrum'?'Magnitude de Fourier logarítmica, DC removido; centro = baixas frequências espaciais. Não identifica objetos.':'Mapa reduzido de um único quadro; não é captura integral nem identificação de objetos.'}</small>
 </>;
}

export default function StructuredVisual({data}){
 if(!validVisual(data))return <small>Representação visual indisponível; consulte o texto da resposta.</small>;
 return <figure className="bn-structured-visual">
  <figcaption>{data.title}</figcaption>
  {data.type==='perceptual_map'?<PixelMap data={data}/>:data.type==='scene'?<VisualScene data={data}/>:data.type==='simulation'?<Simulation data={data}/>:(data.type==='bar_chart'||data.type==='line_chart')?<InteractiveChart key={JSON.stringify(data)} data={data}/>:data.type==='diagram'?<Diagram data={data}/>:<Desktop data={data}/>}
 </figure>;
}
