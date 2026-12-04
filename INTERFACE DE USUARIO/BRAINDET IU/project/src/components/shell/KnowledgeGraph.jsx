import React,{useEffect,useMemo,useState,useRef} from 'react';

// Layout is illustrative, not a semantic metric. Only edges supplied by
// the kernel are drawn. No fabricated points, similarity or learned facts.
export default function KnowledgeGraph({kernel,kind='notes',onOpen,scopeKey}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState(null);
 const [mode,setMode]=useState('2D'),[zoom,setZoom]=useState(1),[angle,setAngle]=useState(0),[pan,setPan]=useState([0,0]);
 const generation=useRef(0),drag=useRef(null);
 async function load(){
   const token=++generation.current;setError('');
   try{const r=await kernel.call(kind==='notes'?'workspace_notes_graph':'workspace_concept_graph');
     if(token!==generation.current)return;
     if(!r?.ok)throw Error(r?.error||'Mapa indisponível');
     setData(r);setSelected(null);
   }catch(e){if(token===generation.current){setData(null);setError(String(e.message||e));}}
 }
 useEffect(()=>{setData(null);setSelected(null);load();return()=>{++generation.current;};},[kind,scopeKey,kernel.call]);
 useEffect(()=>{if(kind!=='notes')return;const f=()=>load();window.addEventListener('aios:notes_changed',f);return()=>window.removeEventListener('aios:notes_changed',f);},[kind,kernel.call]);
 const layout=useMemo(()=>{
   const nodes=(data?.nodes||[]).slice(0,500),ids=new Set(nodes.map(n=>n.id));
   const edges=(data?.edges||[]).filter(e=>ids.has(e.source)&&ids.has(e.target)).slice(0,1500);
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
 },[data]);
 const scale=layout.fit*zoom;
 function project(id){const p=layout.positions.get(id);if(!p)return null;let [x,y,z]=p;let d=1;
   if(mode==='3D'){const xx=x*Math.cos(angle)+z*Math.sin(angle),zz=z*Math.cos(angle)-x*Math.sin(angle);x=xx;d=900/(900+Math.max(-350,Math.min(700,zz*scale)));y=y*.78+zz*.22;}
   return [400+pan[0]+x*scale*d,260+pan[1]+y*scale*d,d];}
 const current=layout.nodes.find(n=>n.id===selected);
 const related=layout.edges.filter(e=>e.source===selected||e.target===selected);
 const labels=new Map(layout.nodes.map(n=>[n.id,n.label]));
 return <div className="bn-knowledge">
   <header><div><h2>{kind==='notes'?'Mapa de notas':'Mapa de conceitos e abstrações'}</h2><small>{layout.nodes.length} nós · {layout.edges.length} relações{data?.truncated||(data?.nodes?.length||0)>500||(data?.edges?.length||0)>1500?' · recorte limitado':''}</small></div>
   <div className="bn-actions"><button aria-pressed={mode==='2D'} onClick={()=>setMode('2D')}>2D</button><button aria-pressed={mode==='3D'} onClick={()=>setMode('3D')}>3D</button><button onClick={()=>{setPan([0,0]);setZoom(1);setAngle(0);}}>Centralizar</button><button onClick={load}>Atualizar</button></div></header>
   {kind==='concept'&&<small>H-MEM da conversa ativa e conceitos registrados · relações candidatas ou composições registradas, não fatos verificados.</small>}
   {error&&<p role="alert">{error}</p>}
   <div className="bn-graph-stage">
   <svg viewBox="0 0 800 520" role="img" aria-label="Mapa de relações reais"
     onWheel={e=>setZoom(v=>Math.max(.25,Math.min(8,v*(e.deltaY>0?.9:1.1))))}
     onPointerDown={e=>{if(e.target!==e.currentTarget)return;drag.current=[e.clientX,e.clientY];e.currentTarget.setPointerCapture(e.pointerId);}}
     onPointerMove={e=>{if(!drag.current)return;const dx=e.clientX-drag.current[0],dy=e.clientY-drag.current[1];drag.current=[e.clientX,e.clientY];if(mode==='3D')setAngle(v=>v+dx*.008);else setPan(v=>[v[0]+dx,v[1]+dy]);}}
     onPointerUp={()=>drag.current=null} onPointerCancel={()=>drag.current=null}>
     {layout.edges.map((e,i)=>{const a=project(e.source),b=project(e.target);return a&&b?<line key={i} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="var(--cyan)" strokeOpacity={selected?(e.source===selected||e.target===selected ? .85 : .08):.25} strokeDasharray={e.status!=='EXPLICIT_LINK'?'4 3':undefined}/>:null;})}
     {layout.nodes.map(n=>{const p=project(n.id);return <g key={n.id} tabIndex={0} role="button" aria-label={n.label} onClick={()=>setSelected(n.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(n.id);}}} style={{cursor:'pointer'}}>
       <circle cx={p[0]} cy={p[1]} r={(selected===n.id?9:5)*p[2]} fill={selected===n.id?'var(--cyan)':'var(--violet)'} stroke="var(--text)" strokeOpacity=".45"/>
       {(layout.nodes.length<=28||selected===n.id)&&<text x={p[0]+9} y={p[1]+3} fontSize="11" fill="var(--text)">{n.label.slice(0,32)}</text>}<title>{n.label}</title></g>;})}
     {!layout.nodes.length&&<text x="400" y="260" textAnchor="middle" fill="var(--muted)">{data?'Nenhum registro neste mapa':'Carregando…'}</text>}
   </svg>
   {current&&<aside className="bn-graph-detail"><strong>{current.label}</strong>{kind==='notes'&&<button onClick={()=>onOpen?.(current.id)}>Abrir nota</button>}<small>{related.length} relações</small>{related.slice(0,30).map((e,i)=><div key={i}><b>{labels.get(e.source)} → {labels.get(e.target)}</b><small>{e.label} · {e.status}{e.source_label?' · '+e.source_label:''}</small>{e.reference&&<small>{e.reference}</small>}{e.status==='CANDIDATE'&&<><small>Termos: {e.terms?.join(', ')}</small><button onClick={async()=>{try{const src=layout.nodes.find(n=>n.id===e.source);const r=await kernel.call('workspace_notes_link',e.source,e.target,src?.revision);if(!r?.ok)throw Error(r?.error||'Vínculo indisponível');await load();}catch(err){setError(String(err.message||err));}}}>Confirmar vínculo</button></>}</div>)}</aside>}
   </div><small>Arraste para {mode==='3D'?'girar':'mover'} · roda para zoom · clique em um nó. Posição gráfica não significa similaridade semântica.</small>
 </div>;
}
