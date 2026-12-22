import React,{useId,useState,useRef,useEffect} from 'react';
import {validVisual,desktopBounds} from './visualSchema.mjs';
import Simulation from './Simulation';
import VisualScene from './VisualScene';
import InteractiveChart from './InteractiveChart';

const short=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;

function diagramLayout(data){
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
 const width=cyclic&&nodes.length>8?860:600;
 let height;
 if(cyclic){
   height=Math.max(440,nodes.length*82);
   nodes.forEach((n,i)=>{const angle=2*Math.PI*i/nodes.length-Math.PI/2;
     positions.set(n.id,{x:width/2+(width/2-100)*Math.cos(angle),y:height/2+(height/2-60)*Math.sin(angle)});});
 }else{
   const rows=new Map();
   for(const n of nodes){const level=levels.get(n.id);if(!rows.has(level))rows.set(level,[]);rows.get(level).push(n);}
   const rowCount=Math.max(...levels.values())+1;
   const maxCols=Math.max(...[...rows.values()].map(row=>row.length));
   height=rowCount*116+30;
   for(const [level,row] of rows)row.forEach((n,i)=>positions.set(n.id,{x:width*(i+.5)/row.length,y:65+level*116}));
   // Dense siblings use the vertical fallback, preserving all links.
   if(maxCols>3){
     height=nodes.length*80+30;
     nodes.forEach((n,i)=>positions.set(n.id,{x:width/2,y:55+80*i}));
   }
 }
 return {positions,width,height};
}

function Diagram({data}){
 const id=useId().replace(/:/g,'');
 const {nodes,edges}=data;
 const {positions,width,height}=diagramLayout(data);
 const boxWidth=176;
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

export default function StructuredVisual({data,kernel,onOpen,inNotes}){
 if(!validVisual(data))return <small>Representação visual indisponível; consulte o texto da resposta.</small>;
 return <figure className="bn-structured-visual">
  <figcaption>{data.title}</figcaption>
  {kernel&&['diagram','scene','bar_chart','line_chart'].includes(data.type)&&<SaveVisual data={data} kernel={kernel} onOpen={onOpen} inNotes={inNotes}/>}

  {data.type==='perceptual_map'?<PixelMap data={data}/>:data.type==='scene'?<VisualScene data={data}/>:data.type==='simulation'?<Simulation data={data}/>:(data.type==='bar_chart'||data.type==='line_chart')?<InteractiveChart key={JSON.stringify(data)} data={data}/>:data.type==='diagram'?(data.nodes.every(n=>Number.isFinite(n.x)&&Number.isFinite(n.y))?<FlowEditor data={data}/>:<Diagram data={data}/>):<Desktop data={data}/>}
 </figure>;
}

// Keep the Markdown readable and preserve the diagram when links are appended.
const marker = /<!--bn-flow-v1 (.+?) -->/g;
export function readFlows(raw) {
  const flows = [];
  const body = raw.replace(marker, (source,json) => {
    try {
      const data = JSON.parse(json);
      if(validVisual(data) && (editableChart(data.type)||data.type==='scene'||(data.type==='diagram' && data.nodes.every(n=>
        Number.isFinite(n.x) && Number.isFinite(n.y) && Math.max(Math.abs(n.x),Math.abs(n.y))<=100000)))){
        flows.push(data);
        return '';
      }
    } catch { /* Keep unrecognized content intact. */ }
    return source;
  });
  return {body,flows};
}
export function writeFlows(body,flows){
  return body + flows.map(flow=>'<!--bn-flow-v1 '+JSON.stringify(flow)
    .replaceAll('<','\\u003c').replaceAll('>','\\u003e')
    .replace(/"(?:\\.|[^"\\])*"/g,token=>token.replaceAll('[','\\u005b'))+' -->').join('');
}

export function FlowEditor({data,onChange,onRemove}) {
  const uid=useId().replace(/:/g,'');
  const svg=useRef(null), gesture=useRef(null);
  const [view,setView]=useState(null), [selected,select]=useState(null);
  const [wire,setWire]=useState(null);
  const {nodes,edges}=data;
  const active=nodes.find(n=>n.id===selected);
  const minX=Math.min(...nodes.map(n=>n.x))-124, minY=Math.min(...nodes.map(n=>n.y))-68;
  const fit={x:minX,y:minY,w:Math.max(...nodes.map(n=>n.x))+124-minX,h:Math.max(...nodes.map(n=>n.y))+68-minY};
  const box=view||fit;
  const change=(id,fields)=>onChange({...data,nodes:nodes.map(n=>n.id===id?{...n,...fields}:n)});
  const point=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.current.getScreenCTM().inverse());
  useEffect(()=>{
    const el=svg.current;
    function zoom(e){
      if(!onChange)return;
      e.preventDefault();
      const p=point(e), k=Math.min(10000/box.w,Math.max(140/box.w,Math.exp(Math.sign(e.deltaY)*.13)));
      setView({x:p.x+(box.x-p.x)*k,y:p.y+(box.y-p.y)*k,w:box.w*k,h:box.h*k});
    }
    el.addEventListener('wheel',zoom,{passive:false});
    return ()=>el.removeEventListener('wheel',zoom);
  },[box,onChange]);
  function start(e){
    if(!onChange || e.button!==0)return;
    const id=e.target.closest('[data-node]')?.dataset.node;
    if(e.target.closest('[data-edge]')){
      select(Number(e.target.closest('[data-edge]').dataset.edge));return;
    }
    select(id||null);
    const node=nodes.find(n=>n.id===id);
    gesture.current={node,box,p:point(e),link:e.target.hasAttribute('data-port')};
    svg.current.setPointerCapture(e.pointerId);
    setView(box);
  }
  function move(e){
    const g=gesture.current;
    if(!g)return;
    const p=point(e);
    if(g.link){setWire({a:g.node,b:p});return;}
    if(g.node){
      const bound=v=>Math.max(-100000,Math.min(100000,Math.round(v)));
      change(g.node.id,{x:bound(g.node.x+p.x-g.p.x),y:bound(g.node.y+p.y-g.p.y)});
    }else setView({...g.box,x:box.x+g.p.x-p.x,y:box.y+g.p.y-p.y});
  }
  function end(e){
    const g=gesture.current;
    gesture.current=null;setWire(null);
    if(!g?.link||e.type!=='pointerup'||edges.length>=16)return;
    const from=g.node.id,to=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-node]')?.dataset.node;
    if(to && from!==to && nodes.some(n=>n.id===to) && !edges.some(l=>l.from===from&&l.to===to))
      onChange({...data,edges:[...edges,{from,to}]});
  }
  function add(){
    const last=active||nodes.at(-1);
    const n={id:crypto.getRandomValues(new Uint32Array(2)).join('-'),label:'Etapa '+(nodes.length+1),x:last.x,y:last.y+112};
    while(nodes.some(v=>v.x===n.x&&v.y===n.y))n.y+=112;
    if(n.y>100000)n.y=0;
    onChange({...data,nodes:[...nodes,n]});select(n.id);setView(null);
  }
  function erase(){
    if(active)onChange({...data,nodes:nodes.filter(n=>n!==active),edges:edges.filter(e=>e.from!==selected&&e.to!==selected)});
    else onChange({...data,edges:edges.filter((_,i)=>i!==selected)});
    select(null);setView(null);
  }
  function clip(a,b){
    const dx=b.x-a.x,dy=b.y-a.y;
    const k=a.shape==='decision'?1/Math.max(.001,Math.abs(dx)/100+Math.abs(dy)/45):1/Math.max(.001,Math.abs(dx)/92,Math.abs(dy)/32);
    return [a.x+dx*k,a.y+dy*k];
  }
  return <div className="bn-flow">
    {onChange?<div className="bn-flow-tools">
      <input aria-label="Nome do diagrama" value={data.title} maxLength={100} onChange={e=>onChange({...data,title:e.target.value})}/>
      <button disabled={nodes.length>=12} onClick={add}>+ Bloco</button>
      <button onClick={()=>setView(null)}>Ajustar</button>
      <button title="Remover diagrama" onClick={onRemove}>×</button>
    </div>:<strong>{data.title}</strong>}
    <svg ref={svg} aria-label={data.title} viewBox={[box.x,box.y,box.w,box.h].join(' ')}
      style={{width:'100%',height:onChange?320:Math.min(460,fit.h),touchAction:onChange?'none':'auto',cursor:onChange?'grab':'default'}}
      onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end}>
      <defs><marker id={uid} markerWidth="7" markerHeight="7" refX="7" refY="3.5" orient="auto"><path d="M0 0L7 3.5L0 7Z" fill="currentColor"/></marker></defs>
      {edges.map((l,i)=>{
        const a=nodes.find(n=>n.id===l.from),b=nodes.find(n=>n.id===l.to);
        const d='M'+clip(a,b)+'L'+clip(b,a);
        return <g key={i} data-edge={i}><path d={d} stroke="transparent" strokeWidth="16"/>
          <path d={d} stroke={selected===i?'#55c6ff':'currentColor'} strokeWidth="1.6" markerEnd={'url(#'+uid+')'}/></g>;
      })}
      {nodes.map(n=><g key={n.id} data-node={n.id} transform={'translate('+n.x+' '+n.y+')'}>
        <g fill="var(--cell,#243957)" stroke={selected===n.id?'#55c6ff':'#8197b5'} strokeWidth="1.6">
          {n.shape==='decision'?<polygon points="0,-45 100,0 0,45 -100,0"/>:<rect x="-92" y="-32" width="184" height="64" rx={n.shape==='end'?32:8}/>}
        </g>
        <foreignObject x="-83" y="-30" width="166" height="60" pointerEvents="none"><div style={{display:'grid',placeItems:'center',textAlign:'center',height:'100%',overflowWrap:'anywhere',fontSize:n.shape==='decision'?10:12,lineHeight:1.1,paddingInline:n.shape==='decision'?24:2}}>{n.label}</div></foreignObject>
        {onChange&&edges.length<16&&<circle data-port="" cy={n.shape==='decision'?45:32} r="8" fill="#6cc3ff" style={{cursor:'crosshair'}}/>}
      </g>)}
      {wire&&<line pointerEvents="none" x1={wire.a.x} y1={wire.a.y} x2={wire.b.x} y2={wire.b.y} stroke="#6cc3ff" strokeDasharray="4 3"/>}
    </svg>
    {onChange&&<div className="bn-flow-tools">
      {active&&<><input aria-label="Texto do bloco" maxLength={72} value={active.label} onChange={e=>change(selected,{label:e.target.value})}/>
        <select aria-label="Forma" value={active.shape||'step'} onChange={e=>change(selected,{shape:e.target.value})}><option value="step">Processo</option><option value="decision">Decisão</option><option value="end">Início / fim</option></select></>}
      {selected!==null&&<button disabled={active&&nodes.length===1} onClick={erase}>Excluir {active?'bloco':'seta'}</button>}
      <small>{edges.length===16?'Limite de 16 setas.':'Arraste o ponto azul até outro bloco para ligar.'} Arraste o fundo para mover e use a roda para ampliar.</small>
    </div>}
  </div>;
}

const editableChart=type=>type==='bar_chart'||type==='line_chart';
export function positioned(data){
  if(data.type!=='diagram'||data.nodes.every(n=>Number.isFinite(n.x)&&Number.isFinite(n.y)))return data;
  const layout=diagramLayout(data);
  return {...data,nodes:data.nodes.map(n=>({...n,...layout.positions.get(n.id)}))};
}

// Recover only explicit, short arrow chains from older plain-text replies.
export function chatVisual(message){
  if(message.visual&&validVisual(message.visual))return message.visual;
  if(message.role!=='ai'||!message.text||message.text.length>12000)return null;
  const lines=message.text.split('\n').filter(line=>/→|->/.test(line));
  if(!lines.length||lines.length>16)return null;
  const nodes=[],edges=[];
  function id(label){
    let node=nodes.find(n=>n.label===label);
    if(!node){node={id:String(nodes.length),label};nodes.push(node);}
    return node.id;
  }
  for(const line of lines){
    const parts=line.trim().replace(/^[-*] +/,'').split(/\s*(?:→|-+>)\s*/);
    if(parts.some(p=>!p||p.length>72||/[{}<>\x60=]/.test(p)))return null;
    for(let i=1;i<parts.length;i++)edges.push({from:id(parts[i-1]),to:id(parts[i])});
  }
  const data={version:1,type:'diagram',title:'Fluxograma da conversa',nodes,edges};
  return validVisual(data)?data:null;
}

function ChartEditor({data,onChange,onRemove}){
  const line=data.type==='line_chart',rows=data.data;
  const limit=line?40:12,minimum=line?2:1;
  const high=Math.max(100,...rows.map(r=>Math.abs(r.value||0)));
  // Stabilize the drag scale until the pointer is released.
  const [extent,setExtent]=useState(null);
  const patch=fields=>{
    const next={...data,...fields};
    if(data.source){delete next.source;next.title=('Adaptação · '+next.title).slice(0,100);}
    onChange(next);
  };
  const row=(i,fields)=>patch({data:rows.map((r,j)=>j===i?{...r,...fields}:r)});
  const valid=validVisual(data);
  return <div className="bn-flow bn-chart-edit">
    <div className="bn-flow-tools">
      <input aria-label="Título do gráfico" maxLength={100} value={data.title} onChange={e=>patch({title:e.target.value})}/>
      <select aria-label="Tipo do gráfico" value={data.type} onChange={e=>patch({type:e.target.value})}>
        <option disabled={rows.length>12||rows.some(r=>r.value===null||r.value<0||r.value>1e12)} value="bar_chart">Barras</option>
        <option disabled={rows.length<2} value="line_chart">Linhas</option>
      </select>
      <input aria-label="Unidade" maxLength={24} value={data.unit} onChange={e=>patch({unit:e.target.value})}/>
      <button title="Remover gráfico" onClick={onRemove}>×</button>
    </div>
    {valid?<InteractiveChart key={data.type+rows.length} data={data}/>:<small role="alert">Preencha título, unidade, nomes distintos e valores válidos. Barras exigem valores não negativos.</small>}
    <div className="bn-chart-rows">{rows.map((r,i)=><div key={i}>
      <input aria-label={'Categoria '+(i+1)} maxLength={72} value={r.label} onChange={e=>row(i,{label:e.target.value})}/>
      <input aria-label={'Ajustar valor '+(i+1)} type="range" min={line?-(extent||high):0} max={extent||high} step="any"
        value={r.value??0} onPointerDown={()=>setExtent(high)} onPointerUp={()=>setExtent(null)} onPointerCancel={()=>setExtent(null)}
        onChange={e=>row(i,{value:+Number(e.target.value).toFixed(2)})}/>
      <input aria-label={'Valor '+(i+1)} type="number" step="any" min={line?-1e16:0} max={line?1e16:1e12}
        value={r.value??''} placeholder="Sem dado" onChange={e=>row(i,{value:e.target.value===''?null:e.target.valueAsNumber})}/>
      <button aria-label={'Remover ponto '+(i+1)} disabled={rows.length<=minimum} onClick={()=>patch({data:rows.filter((_,j)=>i!==j)})}>×</button>
    </div>)}</div>
    <button disabled={rows.length>=limit} onClick={()=>patch({data:[...rows,{label:'Item '+(rows.length+1),value:0}]})}>+ Ponto</button>
  </div>;
}

export function NoteVisual({data,onChange,onRemove,onChat}){
  const [msg,setMsg]=useState(''),[busy,setBusy]=useState(false);
  async function send(){
    setBusy(true);
    try{await onChat(data);setMsg('Salvo na conversa.');}
    catch(e){setMsg(e.message||'Não foi possível confirmar o salvamento.');}
    finally{setBusy(false);}
  }
  return <div className="bn-note-visual">
    {data.type==='diagram'?<FlowEditor data={data} onChange={onChange} onRemove={onRemove}/>:
      editableChart(data.type)&&onChange?<ChartEditor data={data} onChange={onChange} onRemove={onRemove}/>:
      <><StructuredVisual data={data}/>{onChange&&<button onClick={onRemove}>Remover ilustração</button>}</>}
    {onChat&&<div className="bn-flow-tools"><button disabled={busy||!onChange||!validVisual(data)} onClick={send}>Salvar no chat</button><small role="status">{msg}</small></div>}
  </div>;
}

function SaveVisual({kernel,data,onOpen,inNotes}){
  const [title,setTitle]=useState(data.title),[show,toggle]=useState(false),[msg,status]=useState(''),[busy,setBusy]=useState(false);
  function insert(){
    const event=new CustomEvent('aios:insert_visual',{cancelable:true,detail:positioned(data)});
    status(window.dispatchEvent(event)?'Abra uma nota para inserir o visual.':'Inserido no rascunho. Salve a nota para manter a alteração.');
  }
  async function save(){
    setBusy(true);
    try{
      const flow=positioned(data);
      const body=writeFlows('',[flow]);
      const result=await kernel.call('workspace_note_save',null,title.trim(),body,0);
      if(!result?.ok){status(result?.error||'Falha ao salvar');return;}
      const check=await kernel.call('workspace_note_get',result.note.id);
      if(!check?.ok||check.note.body!==body){status('Gravação não confirmada. Confira a lista de notas.');return;}
      window.dispatchEvent(new CustomEvent('aios:notes_changed'));
      toggle(false);status('Nota salva');onOpen?.(result.note.id,result.note.title);
    }catch{status('Falha ao confirmar a gravação. Confira a lista de notas.');}finally{setBusy(false);}
  }
  return <div className="bn-flow-tools bn-visual-save">
    {show&&<input aria-label="Título da nova nota" value={title} maxLength={160} onChange={e=>setTitle(e.target.value)}/>}
    <button type="button" disabled={busy||(show&&!title.trim())} onClick={()=>show?save():toggle(true)}>{show?'Criar nota':'Salvar em notas'}</button>
    {inNotes&&!show&&<button type="button" onClick={insert}>Inserir na nota aberta</button>}
    {show&&<button type="button" disabled={busy} onClick={()=>toggle(false)}>Cancelar</button>}
    {msg&&<small role="status">{msg}</small>}
  </div>;
}
