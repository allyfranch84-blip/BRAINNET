import React,{useEffect,useMemo,useState,useRef} from 'react';

const LAYERS={durable:{name:'H-MEM · relações armazenadas',color:'#38bda7'},
 session:{name:'MOAC · candidatos da sessão',color:'#e7ae55'},
 registered:{name:'FHRR · conceitos registrados',color:'#819df8'},
 abstraction:{name:'FHRR · composições registradas',color:'#c48ceb'}};
const NOTE_STYLES={EXPLICIT_LINK:{name:'Vínculo explícito',color:'#63b8cc'},CANDIDATE:{name:'Associação lexical candidata',color:'#a1a1b5'}};
// Layout is illustrative, not a semantic metric. Only edges supplied by
// the kernel are drawn. No fabricated points, similarity or learned facts.
export default function KnowledgeGraph({kernel,kind='notes',onOpen,scopeKey}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState(null);
 const [mode,setMode]=useState('2D'),[zoom,setZoom]=useState(1),[angle,setAngle]=useState(0),[pan,setPan]=useState([0,0]);
 const [scopeMode,setScopeMode]=useState('archive'),[layers,setLayers]=useState(Object.keys(LAYERS));
 const [noteCandidates,setNoteCandidates]=useState(true);
 const generation=useRef(0),drag=useRef(null);
 async function load(){
   const token=++generation.current;setError('');
   try{const r=kind==='notes'?await kernel.call('workspace_notes_graph'):await kernel.call('workspace_concept_graph',scopeMode);
     if(token!==generation.current)return;
     if(!r?.ok)throw Error(r?.error||'Mapa indisponível');
     setData(r);setSelected(null);
   }catch(e){if(token===generation.current){setData(null);setError(String(e.message||e));}}
 }
 useEffect(()=>{setData(null);setSelected(null);load();return()=>{++generation.current;};},[kind,scopeKey,scopeMode,kernel.call]);
 useEffect(()=>{if(kind!=='notes')return;const f=()=>load();window.addEventListener('aios:notes_changed',f);return()=>window.removeEventListener('aios:notes_changed',f);},[kind,kernel.call]);
 const layout=useMemo(()=>{
   const nodes=(data?.nodes||[]).filter(n=>kind==='notes'||layers.includes(n.layer)).slice(0,500),ids=new Set(nodes.map(n=>n.id));
   const edges=(data?.edges||[]).filter(e=>ids.has(e.source)&&ids.has(e.target)&&(kind!=='notes'||noteCandidates||e.status!=='CANDIDATE')).slice(0,1500);
   const adj=new Map(nodes.map(n=>[n.id,new Set()]));
   edges.forEach(e=>{if(adj.has(e.source)&&adj.has(e.target)){adj.get(e.source).add(e.target);adj.get(e.target).add(e.source);}});
   const seen=new Set(),groups=[];
   for(const n of nodes){if(seen.has(n.id))continue;const q=[n.id];seen.add(n.id);for(let i=0;i<q.length;i++){for(const id of adj.get(q[i])||[]){if(!seen.has(id)){seen.add(id);q.push(id);}}}groups.push(q);}
   groups.sort((a,b)=>b.length-a.length);
   const positions=new Map(),count=groups.length;
   const cols=Math.max(1,Math.ceil(Math.sqrt(count*1.6))),spacing=Math.max(150,Math.sqrt(nodes.length)*34);
   groups.forEach((g,i)=>{
     const cx=(i%cols-(cols-1)/2)*spacing,cy=(Math.floor(i/cols)-(Math.ceil(count/cols)-1)/2)*spacing;
     g.forEach((id,j)=>{const a=j*2.3999632297,r=g.length===1?0:18*Math.sqrt(j+1);positions.set(id,[cx+Math.cos(a)*r,cy+Math.sin(a)*r,((j%7)-3)*15]);});
   });
   return {nodes,edges,positions,fit:Math.min(1,660/Math.max(spacing*cols,200),420/Math.max(spacing*Math.ceil(count/cols),200))};
 },[data,kind,layers,noteCandidates]);
 const scale=layout.fit*zoom;
 function project(id){const p=layout.positions.get(id);if(!p)return null;let [x,y,z]=p;let d=1;
   if(mode==='3D'){const xx=x*Math.cos(angle)+z*Math.sin(angle),zz=z*Math.cos(angle)-x*Math.sin(angle);x=xx;d=900/(900+Math.max(-350,Math.min(700,zz*scale)));y=y*.78+zz*.22;}
   return [400+pan[0]+x*scale*d,260+pan[1]+y*scale*d,d];}
 const current=layout.nodes.find(n=>n.id===selected);
 const related=layout.edges.filter(e=>e.source===selected||e.target===selected);
 const labels=new Map(layout.nodes.map(n=>[n.id,n.label]));
 const diagnostic=data?.diagnostics||{},semantic=diagnostic.semantic||{},totals=data?.layers||{};
 const edgeColor=e=>kind==='notes'?(NOTE_STYLES[e.status]?.color||'#63b8cc'):(LAYERS[e.layer]?.color||'#9ca3af');
 return <div className={'bn-knowledge '+(kind==='concept'?'bn-concept-map':'bn-document-map')}>
   <header><div><h2>{kind==='notes'?'Mapa de notas':'Mapa de conceitos e abstrações'}</h2><small>{layout.nodes.length} nós · {layout.edges.length} relações{data?.truncated||(data?.nodes?.length||0)>500||(data?.edges?.length||0)>1500?' · recorte limitado':''}</small></div>
   <div className="bn-actions"><button aria-pressed={mode==='2D'} onClick={()=>setMode('2D')}>2D</button><button aria-pressed={mode==='3D'} onClick={()=>setMode('3D')}>3D</button><button onClick={()=>{setPan([0,0]);setZoom(1);setAngle(0);}}>Centralizar</button><button onClick={load}>Atualizar</button></div></header>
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
   {error&&<p role="alert">{error}</p>}
   <div className="bn-graph-stage">
   <svg viewBox="0 0 800 520" role="img" aria-label="Mapa de relações reais"
     onWheel={e=>setZoom(v=>Math.max(.25,Math.min(8,v*(e.deltaY>0?.9:1.1))))}
     onPointerDown={e=>{if(e.target!==e.currentTarget)return;drag.current=[e.clientX,e.clientY];e.currentTarget.setPointerCapture(e.pointerId);}}
     onPointerMove={e=>{if(!drag.current)return;const dx=e.clientX-drag.current[0],dy=e.clientY-drag.current[1];drag.current=[e.clientX,e.clientY];if(mode==='3D')setAngle(v=>v+dx*.008);else setPan(v=>[v[0]+dx,v[1]+dy]);}}
     onPointerUp={()=>drag.current=null} onPointerCancel={()=>drag.current=null}>
     {layout.edges.map((e,i)=>{const a=project(e.source),b=project(e.target);return a&&b?<line key={i} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={edgeColor(e)} strokeWidth={e.layer==='abstraction'?2:1.2} strokeOpacity={selected?(e.source===selected||e.target===selected ? .95 : .08):.55} strokeDasharray={e.status==='EXPLICIT_LINK'||e.layer==='abstraction'?undefined:e.layer==='session'?'2 5':'5 3'}/>:null;})}
     {layout.nodes.map(n=>{const p=project(n.id);return <g key={n.id} tabIndex={0} role="button" aria-label={n.label} onClick={()=>setSelected(n.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(n.id);}}} style={{cursor:'pointer'}}>
       {kind==='notes'?<rect x={p[0]-7} y={p[1]-9} width="14" height="18" rx="2" fill="#63b8cc" stroke={selected===n.id?'var(--text)':'#63b8cc'} strokeWidth={selected===n.id?2:1}/>:n.layer==='abstraction'?<path d={'M'+p[0]+' '+(p[1]-9)+' L'+(p[0]+9)+' '+p[1]+' L'+p[0]+' '+(p[1]+9)+' L'+(p[0]-9)+' '+p[1]+' Z'} fill={LAYERS.abstraction.color} stroke={selected===n.id?'var(--text)':'none'}/>:<circle cx={p[0]} cy={p[1]} r={(selected===n.id?9:5)*p[2]} fill={n.layer==='session'?'none':LAYERS[n.layer]?.color||'#9ca3af'} stroke={selected===n.id?'var(--text)':LAYERS[n.layer]?.color||'#9ca3af'} strokeWidth={n.layer==='session'?2:1.3}/>} 
       {(layout.nodes.length<=28||selected===n.id)&&<text x={p[0]+9} y={p[1]+3} fontSize="11" fill="var(--text)">{n.label.slice(0,32)}</text>}<title>{n.label}</title></g>;})}
     {!layout.nodes.length&&<text x="400" y="260" textAnchor="middle" fill="var(--muted)">{error?'Leitura indisponível':data?.nodes?.length?'Nenhum nó nas camadas selecionadas':data?'Nenhum registro recuperado':'Carregando…'}</text>}
   </svg>
   {current&&<aside className="bn-graph-detail"><strong>{current.label}</strong>{kind==='concept'&&<><small>{LAYERS[current.layer]?.name||current.kind} · {current.status}</small>{current.definition&&<p>{current.definition}</p>}{current.chat_scope&&<small>Escopo: {current.chat_scope===scopeKey?'conversa ativa':'outra conversa'}</small>}</>}{kind==='notes'&&<button onClick={()=>onOpen?.(current.id)}>Abrir nota</button>}<small>{related.length} relações</small>{related.slice(0,30).map((e,i)=><div key={i}><b>{labels.get(e.source)} → {labels.get(e.target)}</b><small>{e.label} · {e.status}{e.source_label?' · '+e.source_label:''}</small>{e.reference&&<small>{e.reference}</small>}{e.evidence&&<blockquote>{e.evidence}</blockquote>}{e.origin&&<small>Origem: {e.origin}</small>}{e.status==='CANDIDATE'&&<><small>Termos: {e.terms?.join(', ')}</small><button onClick={async()=>{try{const src=layout.nodes.find(n=>n.id===e.source);const r=await kernel.call('workspace_notes_link',e.source,e.target,src?.revision);if(!r?.ok)throw Error(r?.error||'Vínculo indisponível');await load();}catch(err){setError(String(err.message||err));}}}>Confirmar vínculo</button></>}</div>)}</aside>}
   </div><small>Arraste para {mode==='3D'?'girar':'mover'} · roda para zoom · clique em um nó. Posição gráfica não significa similaridade semântica.</small>
 </div>;
}
