import React,{useEffect,useMemo,useState,useRef} from 'react';
import {temporalIndex,temporalSlice,projectPoint,chooseLabels} from './graphViewport.mjs';

const LAYERS={durable:{name:'H-MEM · relações armazenadas',color:'#38bda7'},
 session:{name:'MOAC · candidatos da sessão',color:'#e7ae55'},
 registered:{name:'FHRR · conceitos registrados',color:'#819df8'},
 abstraction:{name:'FHRR · composições registradas',color:'#c48ceb'}};
const NOTE_STYLES={EXPLICIT_LINK:{name:'Vínculo explícito',color:'#63b8cc'},CANDIDATE:{name:'Associação lexical candidata',color:'#a1a1b5'}};
// Layout is illustrative, not a semantic metric. Only edges supplied by
// the kernel are drawn. No fabricated points, similarity or learned facts.
export default function KnowledgeGraph({kernel,kind='notes',onOpen,scopeKey}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState(null);
 const [mode,setMode]=useState('2D'),[zoom,setZoom]=useState(1),[rotation,setRotation]=useState({yaw:0,pitch:-.28,roll:0}),[pan,setPan]=useState([0,0]);
 const [search,setSearch]=useState(''),[labelMode,setLabelMode]=useState('auto'),[focusOnly,setFocusOnly]=useState(false);
 const [timeStep,setTimeStep]=useState(0),[playing,setPlaying]=useState(false),[speed,setSpeed]=useState(1),[unknown,setUnknown]=useState(false);
 const [scopeMode,setScopeMode]=useState('archive'),[layers,setLayers]=useState(Object.keys(LAYERS));
 const [noteCandidates,setNoteCandidates]=useState(true);
 const generation=useRef(0),drag=useRef(null);
 async function load(){
   const token=++generation.current;setError('');
   try{const r=kind==='notes'?await kernel.call('workspace_notes_graph'):await kernel.call('workspace_concept_graph',scopeMode);
     if(token!==generation.current)return;
     if(!r?.ok)throw Error(r?.error||'Mapa indisponível');
     setData(r);setSelected(null);setPlaying(false);setTimeStep(Math.max(0,temporalIndex(r).steps.length-1));
   }catch(e){if(token===generation.current){setData(null);setError(String(e.message||e));}}
 }
 useEffect(()=>{setData(null);setSelected(null);load();return()=>{++generation.current;};},[kind,scopeKey,scopeMode,kernel.call]);
 useEffect(()=>{if(kind!=='notes')return;const f=()=>load();window.addEventListener('aios:notes_changed',f);return()=>window.removeEventListener('aios:notes_changed',f);},[kind,kernel.call]);
 const timeline=useMemo(()=>temporalIndex(data),[data]);
 const cut=timeline.steps[Math.min(timeStep,Math.max(0,timeline.steps.length-1))]??-Infinity;
 useEffect(()=>{if(!playing||mode!=='4D')return;const t=setInterval(()=>setTimeStep(v=>Math.min(v+1,timeline.steps.length-1)),Math.max(100,850/speed));return()=>clearInterval(t);},[playing,mode,speed,timeline.steps.length]);
 useEffect(()=>{if(timeStep>=timeline.steps.length-1)setPlaying(false);},[timeStep,timeline.steps.length]);
 const layout=useMemo(()=>{
   const nodes=(data?.nodes||[]).filter(n=>kind==='notes'||layers.includes(n.layer)).slice(0,500),ids=new Set(nodes.map(n=>n.id));
   const edges=(data?.edges||[]).filter(e=>ids.has(e.source)&&ids.has(e.target)&&(kind!=='notes'||noteCandidates||e.status!=='CANDIDATE')).slice(0,1500);
   const adj=new Map(nodes.map(n=>[n.id,new Set()]));
   edges.forEach(e=>{if(adj.has(e.source)&&adj.has(e.target)){adj.get(e.source).add(e.target);adj.get(e.target).add(e.source);}});
   const seen=new Set(),groups=[];
   for(const n of nodes){if(seen.has(n.id))continue;const q=[n.id];seen.add(n.id);for(let i=0;i<q.length;i++){for(const id of adj.get(q[i])||[]){if(!seen.has(id)){seen.add(id);q.push(id);}}}groups.push(q);}
   groups.sort((a,b)=>b.length-a.length);
   const positions=new Map(),count=groups.length;
   const cols=Math.max(1,Math.ceil(Math.sqrt(count*1.6))),spacing=Math.max(180,72*Math.sqrt(groups[0]?.length||1)+75);
   groups.forEach((g,i)=>{
     const cx=(i%cols-(cols-1)/2)*spacing,cy=(Math.floor(i/cols)-(Math.ceil(count/cols)-1)/2)*spacing;
     g.forEach((id,j)=>{const a=j*2.3999632297,r=g.length===1?0:34*Math.sqrt(j+1);positions.set(id,[cx+Math.cos(a)*r,cy+Math.sin(a)*r,((j%7)-3)*24]);});
   });
   const all=[...positions.values()];const extentX=Math.max(100,...all.map(p=>Math.abs(p[0])+30)),extentY=Math.max(80,...all.map(p=>Math.abs(p[1])+30));
   return {nodes,edges,positions,fit:Math.min(1.6,350/extentX,218/extentY)};
 },[data,kind,layers,noteCandidates]);
 const visible=mode==='4D'?temporalSlice(layout.nodes,layout.edges,timeline,cut,unknown):layout;
 const scale=layout.fit*zoom;
 const current=visible.nodes.find(n=>n.id===selected);
 const related=visible.edges.filter(e=>e.source===selected||e.target===selected);
 const neighbors=new Set([selected,...related.flatMap(e=>[e.source,e.target])]);
 const shownNodes=focusOnly&&current?visible.nodes.filter(n=>neighbors.has(n.id)):visible.nodes;
 const shownIds=new Set(shownNodes.map(n=>n.id));
 const shownEdges=visible.edges.filter(e=>shownIds.has(e.source)&&shownIds.has(e.target));
 const points=new Map(shownNodes.map(n=>[n.id,projectPoint(layout.positions.get(n.id),{...rotation,scale,pan,flat:mode==='2D'})]));
 const project=id=>points.get(id);
 const labels=new Map(layout.nodes.map(n=>[n.id,n.label]));
 const query=search.trim().toLocaleLowerCase();
 const matches=n=>!!query&&String(n.label).toLocaleLowerCase().includes(query);
 const names=chooseLabels(shownNodes.filter(n=>n.id===selected||matches(n)||labelMode==='all'||(labelMode==='auto'&&(shownNodes.length<=60||neighbors.has(n.id)||zoom>2))).map(n=>({
   id:n.id,label:n.label,point:project(n.id),required:n.id===selected,priority:(n.id===selected?1000:0)+(matches(n)?500:0)+(neighbors.has(n.id)?100:0)+(n.layer==='abstraction'?10:0)
 })),{limit:labelMode==='all'?100:36});
 const diagnostic=data?.diagnostics||{},semantic=diagnostic.semantic||{};
 // Compute counts from actual nodes, not optional experimental API metadata.
 const totals=Object.fromEntries(Object.keys(LAYERS).map(k=>[k,(data?.nodes||[]).filter(n=>n.layer===k).length]));
 const resetView=()=>{setPan([0,0]);setZoom(1);setRotation({yaw:0,pitch:-.28,roll:0});};
 const dateLabel=t=>Number.isFinite(t)?new Date(t).toLocaleString('pt-BR'):'sem data registrada';
 function pointerDown(e){
   if(e.button!==0&&e.button!==2)return;
   const target=e.target.closest?.('[data-node-id]');
   drag.current={id:e.pointerId,button:e.button,x:e.clientX,y:e.clientY,dist:0,target:target?.getAttribute('data-node-id'),roll:e.shiftKey};
   e.currentTarget.setPointerCapture(e.pointerId);e.preventDefault();
 }
 function pointerMove(e){
   const d=drag.current;if(!d||d.id!==e.pointerId)return;
   const dx=e.clientX-d.x,dy=e.clientY-d.y;d.x=e.clientX;d.y=e.clientY;d.dist+=Math.hypot(dx,dy);
   const box=e.currentTarget.getBoundingClientRect(),factor=Math.max(.001,Math.min(box.width/800,box.height/520));
   if(d.button===2||mode==='2D')setPan(v=>[v[0]+dx/factor,v[1]+dy/factor]);
   else if(d.roll)setRotation(v=>({...v,roll:v.roll+dx*.008}));
   else setRotation(v=>({...v,yaw:v.yaw+dx*.008,pitch:v.pitch+dy*.008}));
 }
 function pointerUp(e){
   const d=drag.current;if(!d||d.id!==e.pointerId)return;
   drag.current=null;if(d.button===0&&d.dist<5&&d.target)setSelected(d.target);
   if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
 }
 const edgeColor=e=>kind==='notes'?(NOTE_STYLES[e.status]?.color||'#63b8cc'):(LAYERS[e.layer]?.color||'#9ca3af');
 return <div className={'bn-knowledge '+(kind==='concept'?'bn-concept-map':'bn-document-map')}>
   <header><div><h2>{kind==='notes'?'Mapa de notas':'Mapa de conceitos e abstrações'}</h2><small>{shownNodes.length} nós · {shownEdges.length} relações{data?.truncated||(data?.nodes?.length||0)>500||(data?.edges?.length||0)>1500?' · recorte limitado':''}</small></div>
   <div className="bn-actions"><button aria-pressed={mode==='2D'} onClick={()=>setMode('2D')}>2D</button><button aria-pressed={mode==='3D'} onClick={()=>setMode('3D')}>3D</button>{kind==='concept'&&<button aria-pressed={mode==='4D'} onClick={()=>setMode('4D')}>4D · tempo</button>}<button onClick={resetView}>Centralizar</button><button onClick={load}>Atualizar</button></div></header>
   {kind==='concept'?<>
     <div className="bn-map-controls"><label>Escopo <select value={scopeMode} onChange={e=>{setData(null);setScopeMode(e.target.value);}}><option value="archive">Conversas salvas e sessão ativa</option><option value="active_chat">Somente conversa ativa</option></select></label><small>Conceitos globais FHRR aparecem nos dois escopos.</small></div>
     <div className="bn-map-legend">{Object.entries(LAYERS).map(([id,s])=><label key={id} style={{'--layer-color':s.color}}><input type="checkbox" checked={layers.includes(id)} onChange={e=>setLayers(old=>e.target.checked?[...old,id]:old.filter(v=>v!==id))}/><span className={'bn-layer-dot bn-layer-'+id}/><span>{s.name} <b>{totals[id]??0}</b></span></label>)}</div>
     <small>Relações armazenadas e composições registradas não equivalem a fatos validados. Identidades de conversas distintas permanecem separadas.</small>
     <details className="bn-map-diagnostics" open={data&&!data.nodes.length?true:undefined}><summary>Diagnóstico de aquisição e armazenamento</summary>
       <div>Conversas consultadas: {diagnostic.scopes_scanned??'—'} · H-MEM: {diagnostic.hmem_state?.join(', ')||'—'} · Arquivo P-DAG: {diagnostic.pdag_file_exists===undefined?'—':diagnostic.pdag_file_exists?'encontrado':'não encontrado'}</div>
       <div>Candidatos na RAM (toda a sessão): {diagnostic.session_candidates??'—'} · Unidades adicionadas nesta sessão: {diagnostic.durable_units_added_session??'—'} · Fatos promovidos: {diagnostic.facts_promoted??'—'}</div>
       <div>Última extração: {semantic.last||'—'}</div>
       {!!semantic.counts&&<div>{Object.entries(semantic.counts).map(([k,v])=><span key={k} className="bn-map-counter">{k}: {v} </span>)}</div>}
       {diagnostic.warnings?.map(w=><div key={w} role="status">{w}</div>)}
       {data&&!data.nodes.length&&<p>Nenhum registro foi recuperado das fontes consultadas. A ausência pode ser falta de aquisição, banco ausente ou recorte de escopo. O mapa não cria conceitos artificiais.</p>}
     </details>
   </>:<div className="bn-map-legend"><span className="bn-note-symbol"/> Documento salvo <span style={{color:NOTE_STYLES.EXPLICIT_LINK.color}}>━ Vínculo explícito</span><label><input type="checkbox" checked={noteCandidates} onChange={e=>setNoteCandidates(e.target.checked)}/><span>┄ Associações lexicais candidatas</span></label><small>Não representa conhecimento semântico aprendido.</small></div>}
   <div className="bn-map-controls"><label>Buscar <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Conceito ou relação"/></label><label>Rótulos <select value={labelMode} onChange={e=>setLabelMode(e.target.value)}><option value="auto">Automáticos</option><option value="all">Mais rótulos</option><option value="selected">Somente seleção e busca</option></select></label><label><input type="checkbox" checked={focusOnly} onChange={e=>setFocusOnly(e.target.checked)}/> Vizinhos da seleção</label><button onClick={()=>setSelected(null)}>Limpar seleção</button>{mode!=='2D'&&<><button onClick={()=>setRotation({yaw:0,pitch:0,roll:0})}>Frente</button><button onClick={()=>setRotation({yaw:Math.PI/2,pitch:0,roll:0})}>Lado</button><button onClick={()=>setRotation({yaw:0,pitch:Math.PI/2,roll:0})}>Topo</button></>}</div>
   {mode==='4D'&&<div className="bn-map-timeline"><strong>Histórico de aquisição registrado</strong><small>Recorte acumulado das relações datadas. Não reconstrói estados antigos nem mudanças não registradas.</small><div className="bn-map-controls"><button disabled={timeline.steps.length<2} onClick={()=>{if(!playing&&timeStep>=timeline.steps.length-1)setTimeStep(0);setPlaying(v=>!v);}}>{playing?'Pausar':'Reproduzir'}</button><button disabled={!timeline.steps.length} onClick={()=>{setPlaying(false);setTimeStep(Math.max(0,timeline.steps.length-1));}}>Mais recente</button><label>Velocidade <select value={speed} onChange={e=>setSpeed(Number(e.target.value))}><option value={.5}>0,5×</option><option value={1}>1×</option><option value={2}>2×</option></select></label><label><input type="checkbox" checked={unknown} onChange={e=>setUnknown(e.target.checked)}/> Incluir registros sem data (não históricos)</label></div><input aria-label="Instante de aquisição" type="range" min={0} max={Math.max(0,timeline.steps.length-1)} value={Math.min(timeStep,Math.max(0,timeline.steps.length-1))} disabled={timeline.steps.length<2} onChange={e=>{setPlaying(false);setTimeStep(Number(e.target.value));}}/><small>{timeline.steps.length?dateLabel(cut)+' · '+(timeStep+1)+'/'+timeline.steps.length:'Nenhuma data de aquisição fornecida pelo kernel.'} · {timeline.edgeTimes.size} relações datadas</small></div>}
   {error&&<p role="alert">{error}</p>}
   <div className="bn-graph-stage">
   <svg viewBox="0 0 800 520" role="img" aria-label="Mapa de relações reais"
     onWheel={e=>setZoom(v=>Math.max(.25,Math.min(8,v*(e.deltaY>0?.9:1.1))))}
     onContextMenu={e=>e.preventDefault()} onPointerDown={pointerDown} onPointerMove={pointerMove}
     onPointerUp={pointerUp} onPointerCancel={()=>drag.current=null} onLostPointerCapture={()=>drag.current=null}>
     {shownEdges.map((e,i)=>{const a=project(e.source),b=project(e.target);return a&&b?<line key={i} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={edgeColor(e)} strokeWidth={e.layer==='abstraction'?2:1.2} strokeOpacity={selected?(e.source===selected||e.target===selected ? .95 : .08):.55} strokeDasharray={e.status==='EXPLICIT_LINK'||e.layer==='abstraction'?undefined:e.layer==='session'?'2 5':'5 3'}/>:null;})}
     {[...shownNodes].sort((a,b)=>project(b.id)[3]-project(a.id)[3]).map(n=>{const p=project(n.id);return <g key={n.id} data-node-id={n.id} opacity={query&&!matches(n)&&n.id!==selected ? .22 : 1} tabIndex={0} role="button" aria-label={n.label} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(n.id);}}} style={{cursor:'pointer'}}>
       {kind==='notes'?<rect x={p[0]-7} y={p[1]-9} width="14" height="18" rx="2" fill="#63b8cc" stroke={selected===n.id?'var(--text)':'#63b8cc'} strokeWidth={selected===n.id?2:1}/>:n.layer==='abstraction'?<path d={'M'+p[0]+' '+(p[1]-9)+' L'+(p[0]+9)+' '+p[1]+' L'+p[0]+' '+(p[1]+9)+' L'+(p[0]-9)+' '+p[1]+' Z'} fill={LAYERS.abstraction.color} stroke={selected===n.id?'var(--text)':'none'}/>:<circle cx={p[0]} cy={p[1]} r={(selected===n.id?9:5)*p[2]} fill={n.layer==='session'?'none':LAYERS[n.layer]?.color||'#9ca3af'} stroke={selected===n.id?'var(--text)':LAYERS[n.layer]?.color||'#9ca3af'} strokeWidth={n.layer==='session'?2:1.3}/>} 
       {names.has(n.id)&&<g pointerEvents="none"><rect x={names.get(n.id).x} y={names.get(n.id).y} width={names.get(n.id).w} height={16} rx="3" fill="var(--bg-b, #111827)" fillOpacity=".87"/><text x={names.get(n.id).x+4} y={names.get(n.id).y+12} fontSize="10" fill="var(--text)">{names.get(n.id).label}</text></g>}<title>{n.label}</title></g>;})}
     {!shownNodes.length&&<text x="400" y="260" textAnchor="middle" fill="var(--muted)">{error?'Leitura indisponível':data?.nodes?.length?'Nenhum nó nas camadas selecionadas':data?'Nenhum registro recuperado':'Carregando…'}</text>}
   </svg>
   {current&&<aside className="bn-graph-detail"><strong>{current.label}</strong>{kind==='concept'&&<><small>{LAYERS[current.layer]?.name||current.kind} · {current.status}</small>{current.definition&&<p>{current.definition}</p>}{timeline.times.has(current.id)&&<small>Primeira data disponível no recorte: {dateLabel(timeline.times.get(current.id))}</small>}{current.chat_scope&&<small>Escopo: {current.chat_scope===scopeKey?'conversa ativa':'outra conversa'}</small>}</>}{kind==='notes'&&<button onClick={()=>onOpen?.(current.id)}>Abrir nota</button>}<small>{related.length} relações</small>{related.slice(0,30).map((e,i)=><div key={i}><b>{labels.get(e.source)} → {labels.get(e.target)}</b><small>{e.label} · {e.status}{e.source_label?' · '+e.source_label:''}</small>{e.reference&&<small>{e.reference}</small>}{timeline.edgeTimes.has(e)&&<small>Registro da fonte: {dateLabel(timeline.edgeTimes.get(e))}</small>}{e.evidence&&<blockquote>{e.evidence}</blockquote>}{e.origin&&<small>Origem: {e.origin}</small>}{e.status==='CANDIDATE'&&<><small>Termos: {e.terms?.join(', ')}</small><button onClick={async()=>{try{const src=layout.nodes.find(n=>n.id===e.source);const r=await kernel.call('workspace_notes_link',e.source,e.target,src?.revision);if(!r?.ok)throw Error(r?.error||'Vínculo indisponível');await load();}catch(err){setError(String(err.message||err));}}}>Confirmar vínculo</button></>}</div>)}</aside>}
   </div><small>{mode==='2D'?'Arraste para mover':'Esquerdo: girar horizontal/vertical · Shift + esquerdo: inclinar'} · Direito: mover · Roda: zoom · Clique: selecionar. Posição gráfica não significa similaridade semântica.</small>
 </div>;
}
