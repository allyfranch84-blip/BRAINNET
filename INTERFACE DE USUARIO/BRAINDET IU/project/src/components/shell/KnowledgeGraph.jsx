import React,{useEffect,useMemo,useState,useRef} from 'react';
import {RELATION_TYPES,relationType,allowedRelation,graphDomain,domainColor,organicLayout,sphericalLayout,graphAdjacency,cellRadius,labelOpacity,detailNodes,fluidOffset,responsePremises} from './conceptGraphLayout.js';

const LAYERS={durable:{name:'H-MEM · nós armazenados',color:'#38bda7'},
 session:{name:'MOAC · nós candidatos da sessão',color:'#e7ae55'},
 registered:{name:'FHRR · conceitos registrados',color:'#819df8'},
 abstraction:{name:'FHRR · composições registradas',color:'#c48ceb'},
 derived:{name:'Abstrações candidatas (projeção)',color:'#bd8af4'}};
const NOTE_STYLES={EXPLICIT_LINK:{name:'Vínculo explícito',color:'#63b8cc'},CANDIDATE:{name:'Associação lexical candidata',color:'#a1a1b5'}};
const IDENTITY=[1,0,0,0];
function multiply([a,x,y,z],[b,u,v,w]){
 return [a*b-x*u-y*v-z*w,a*u+b*x+y*w-z*v,a*v+b*y+z*u-x*w,a*w+b*z+x*v-y*u];
}
function trackball([x,y]){
 x=(x-400)/260;y=(y-260)/260;
 const r=Math.hypot(x,y);
 return r>=1?[x/r,y/r,0]:[x,y,Math.sqrt(1-r*r)];
}
function orbit(camera,start,end){
 const [x,y,z]=trackball(start),[u,v,w]=trackball(end);
 const q=[1+x*u+y*v+z*w,y*w-z*v,z*u-x*w,x*v-y*u];
 const norm=Math.hypot(...q);
 return norm>1e-9?multiply(q.map(v=>v/norm),camera):camera;
}
function rotate([a,x,y,z],point){
 return multiply(multiply([a,x,y,z],[0,...point]),[a,-x,-y,-z]).slice(1);
}
function localPoint(e){
 const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(e.currentTarget.getScreenCTM().inverse());
 return [point.x,point.y];
}
export default function KnowledgeGraph({kernel,kind='notes',onOpen,scopeKey}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState(null);
 const [mode,setMode]=useState('2D'),[zoom,setZoom]=useState(1),[camera,setCamera]=useState(IDENTITY),[pan,setPan]=useState([0,0]);
 const [scopeMode,setScopeMode]=useState('archive'),[layers,setLayers]=useState(Object.keys(LAYERS));
 const [noteCandidates,setNoteCandidates]=useState(true);
 const [relationMode,setRelationMode]=useState('integrated'),[relationFilters,setRelationFilters]=useState(Object.keys(RELATION_TYPES));
 const [colorMode,setColorMode]=useState('domain'),[showValues,setShowValues]=useState(false),[domainFilter,setDomainFilter]=useState('');
 const previousLayout=useRef({scope:null,positions:new Map()});
 const previousSphere=useRef({scope:null,positions:new Map()});
 const [panel,setPanel]=useState(null);
 const [animate,setAnimate]=useState(true),[phase,setPhase]=useState(0);
 const [reducedMotion,setReducedMotion]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches);
 const [pageVisible,setPageVisible]=useState(()=>!document.hidden);
 const [dragging,setDragging]=useState(false);
 useEffect(()=>{
   const media=window.matchMedia('(prefers-reduced-motion: reduce)');
   const update=()=>setReducedMotion(media.matches),visibility=()=>setPageVisible(!document.hidden);
   media.addEventListener('change',update);document.addEventListener('visibilitychange',visibility);
   update();visibility();
   return()=>{media.removeEventListener('change',update);document.removeEventListener('visibilitychange',visibility);};
 },[]);
 useEffect(()=>{
   if(kind!=='concept'||!animate||reducedMotion||!pageVisible||dragging||panel||!data||!data.nodes?.length)return;
   let last=performance.now();
   const timer=window.setInterval(()=>{
     const now=performance.now(),dt=Math.min(.15,(now-last)/1000);last=now;
     setPhase(v=>v+dt);
   },83);
   return()=>window.clearInterval(timer);
 },[kind,animate,reducedMotion,pageVisible,dragging,panel,data]);
 const togglePanel=name=>setPanel(old=>old===name?null:name);
 const generation=useRef(0),drag=useRef(null),stage=useRef(null),lastPick=useRef(null);
 useEffect(()=>{
   const el=stage.current;
   const wheel=e=>{e.preventDefault();const step=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?520:1);setZoom(v=>Math.max(.25,Math.min(8,v*Math.exp(-step*.0015))));};
   el.addEventListener('wheel',wheel,{passive:false});
   return ()=>el.removeEventListener('wheel',wheel);
 },[]);
 const [timeMode,setTimeMode]=useState('space'),[timeIndex,setTimeIndex]=useState(0);
 const eventTimes=useMemo(()=>[...new Set((data?.edges||[]).map(e=>e.timestamp).filter(Number.isFinite))].sort((a,b)=>a-b),[data]);
 const at=eventTimes[Math.min(timeIndex,eventTimes.length-1)];
 async function load(){
   const token=++generation.current;setError('');
   try{const r=kind==='notes'?await kernel.call('workspace_notes_graph'):await kernel.call('workspace_concept_graph',scopeMode);
     if(token!==generation.current)return;
     if(!r?.ok)throw Error(r?.error||'Mapa indisponível');
     setData(r);setSelected(old=>r.nodes?.some(n=>n.id===old)?old:null);
   }catch(e){if(token===generation.current){setData(null);setError(String(e.message||e));}}
 }
 useEffect(()=>{setData(null);setSelected(null);load();return()=>{++generation.current;};},[kind,scopeKey,scopeMode,kernel.call]);
 useEffect(()=>{if(kind!=='notes')return;const f=()=>load();window.addEventListener('aios:notes_changed',f);return()=>window.removeEventListener('aios:notes_changed',f);},[kind,kernel.call]);
 const [maintenance,setMaintenance]=useState(null),[maintenanceBusy,setMaintenanceBusy]=useState(false),[allowResearch,setAllowResearch]=useState(false),[studySeed,setStudySeed]=useState(''),[teacherMode,setTeacherMode]=useState('economic'),[maintenanceError,setMaintenanceError]=useState('');
 const [activity,setActivity]=useState(null),[showActivity,setShowActivity]=useState(true);
 useEffect(()=>{
   if(kind!=='concept'||!showActivity){setActivity(null);return;}
   let live=true,busy=false;
   setActivity(null);
   async function poll(){
     if(busy)return;busy=true;
     try{
       const r=await kernel.call('workspace_concept_activity',scopeMode);
       if(live)setActivity(r?.ok&&r.schema==='OC.map.1'?{...r,view:scopeMode,chat:scopeKey}:null);
     }catch(e){if(live)setActivity(null);}
     finally{busy=false;}
   }
   poll();const timer=window.setInterval(poll,2000);
   return()=>{live=false;window.clearInterval(timer);};
 },[kind,showActivity,scopeMode,scopeKey,kernel.call]);
 // Local expiry even if the bridge stops answering.
 useEffect(()=>{
   if(!activity?.remaining_ms)return;
   const timer=window.setTimeout(()=>setActivity(old=>old===activity?null:old),activity.remaining_ms);
   return()=>window.clearTimeout(timer);
 },[activity]);
 const changeRef=useRef(null);
 useEffect(()=>{
   if(kind!=='concept')return;
   let live=true,busy=false;
   async function poll(){
     if(busy)return;busy=true;
     try{const r=await kernel.call('workspace_memory_maintenance','status');
       if(!live)return;
       if(!r?.ok)throw Error(r?.error||'Manutenção indisponível');
       setMaintenance(r);
       const key=[r.counts?.added,r.counts?.pruned,r.counts?.learned,r.counts?.reviews].join(':');
       if(changeRef.current!==null&&changeRef.current!==key)load();
       changeRef.current=key;
     }catch(e){if(live)setMaintenanceError(String(e.message||e));}
     finally{busy=false;}
   }
   poll();const timer=setInterval(poll,5000);
   return()=>{live=false;clearInterval(timer);};
 },[kind,kernel.call,scopeMode,scopeKey]);
 async function toggleMaintenance(){
   if(!maintenance||maintenanceBusy)return;
   setMaintenanceBusy(true);setMaintenanceError('');
   try{
     const r=await kernel.call('workspace_memory_maintenance',maintenance.running?'pause':'start',allowResearch,null,teacherMode);
     if(!r?.ok)throw Error(r?.error||'Operação indisponível');
     setMaintenance(r);
   }catch(e){setMaintenanceError(String(e.message||e));}
   finally{setMaintenanceBusy(false);}
 }
 async function queueAction(action){
   if(maintenanceBusy)return;
   setMaintenanceBusy(true);setMaintenanceError('');
   try{
     const values=action==='enqueue'?studySeed.split(/\r?\n/).map(s=>s.trim()).filter(Boolean):null;
     const r=await kernel.call('workspace_memory_maintenance',action,false,values);
     if(!r?.ok)throw Error(r?.error||'Fila indisponível');
     setMaintenance(r);
     if(action==='enqueue')setStudySeed('');
   }catch(e){setMaintenanceError(String(e.message||e));}
   finally{setMaintenanceBusy(false);}
 }
 const queueDetails={DOCUMENT_ARCHIVED:'Documento arquivado; estudo pendente',DOCUMENT_STUDYING:'Estudo segmentado em andamento',DOCUMENT_WINDOWS_COMPLETE:'Segmentos elegíveis concluídos',NO_NEW_UNITS:'Relações já presentes',NO_SUPPORTED_CLAUSE:'Texto lido; nenhuma relação reconhecida',NEW_RELATIONS:'Novas relações admitidas',FETCH_LIMIT:'Limite de leitura atingido',WIKIPEDIA_IDENTITY_UNCONFIRMED:'Identidade do artigo não confirmada',SOURCE_RECORD_INVALID_OR_MISSING:'Fonte não recuperada ou inválida'};
 const queueLabels={ATTEMPTS_EXHAUSTED:'Limite de tentativas atingido',PENDING:'Pendente',INCORPORATED:'Incorporado',ARCHIVED_NO_NEW_RELATION:'Arquivado sem novas relações',NO_SOURCE:'Fonte não encontrada',NETWORK_ERROR:'Falha de rede',UNSUPPORTED_SOURCE:'Fonte não suportada'};
 const maintenanceLabels={PAUSED:'Pausado',PAUSING:'Pausando',STARTED:'Iniciado',BATCH_COMPLETE:'Lote concluído',CACHE_RECLAIMED:'Cache FHRR reduzido',SWEEP_COMPLETE:'Ciclo concluído',ACTIVE_TASK:'Aguardando tarefa',RESOURCE_PRESSURE:'Aguardando recursos',RESEARCHING:'Pesquisando fonte pública',QUEUE_RESEARCH:'Processando fila',DOCUMENT_ARCHIVED:'Documento arquivado',DOCUMENT_STUDYING:'Estudando segmento',TEACHER_RUNNING:'Professor local estudando',TEACHER_ADMITTED:'Propostas do professor incorporadas',TEACHER_NO_GROUNDED_PROPOSAL:'Professor sem proposta admissível',TEACHER_REJECTED:'Saída neural rejeitada',QUEUE_COMPLETE:'Item processado',QUEUE_FAILED:'Falha em item da fila',INVESTIGATING_HYPOTHESIS:'Investigando hipótese',CO_MENTION_UNVERIFIED:'Trecho relacionado localizado (não verificado)',NO_MATCH_IN_RETURNED_EXCERPTS:'Sem correspondência nos trechos consultados',RESEARCH_RETRY_LATER:'Falha de consulta; nova tentativa permitida',SOURCE_ADMITTED:'Relações admitidas',NO_EXACT_SOURCE:'Sem fonte exata',NO_NEW_RELATION:'Sem relação nova',NO_PUBLIC_MEMORY:'Sem memória pública disponível',PUBLIC_SEED_REQUIRED:'Informe um tema público inicial',NO_ELIGIBLE_PUBLIC_UNITS:'Sem unidades públicas elegíveis neste lote',SLICE_LIMIT:'Limite do lote',BATCH_UNAVAILABLE:'Lote indisponível',RESEARCH_DISABLED:'Pesquisa desativada',ERROR:'Erro'};
 const layout=useMemo(()=>{
   let nodes=(data?.nodes||[]).filter(n=>kind==='notes'||(layers.includes(n.layer)&&(showValues||n.kind!=='relation_value'))).slice(0,500);
   let ids=new Set(nodes.map(n=>n.id));
   let edges=(data?.edges||[]).filter(e=>ids.has(e.source)&&ids.has(e.target)&&(kind!=='notes'||noteCandidates||e.status!=='CANDIDATE')&&(kind!=='concept'||allowedRelation(e,relationMode,relationFilters))).slice(0,1500);
   if(kind==='concept'){
     if(relationMode==='abstract'){
       const linked=new Set(edges.flatMap(e=>[e.source,e.target]));
       nodes=nodes.filter(n=>linked.has(n.id));
     }else if(relationMode==='direct')nodes=nodes.filter(n=>n.kind!=='shared_facet_candidate'&&n.kind!=='composition_candidate'&&n.layer!=='abstraction');
     if(domainFilter){
       const base=new Set(nodes.filter(n=>graphDomain(n)===domainFilter).map(n=>n.id));
       const near=new Set(base);
       for(const e of edges)if(base.has(e.source)||base.has(e.target)){near.add(e.source);near.add(e.target);}
       nodes=nodes.filter(n=>near.has(n.id));
     }
     ids=new Set(nodes.map(n=>n.id));edges=edges.filter(e=>ids.has(e.source)&&ids.has(e.target));
     const previous=previousLayout.current.scope===scopeMode?previousLayout.current.positions:new Map();
     const placed=organicLayout(nodes,edges,previous,true);
     const values=[...placed.values()],extentX=Math.max(100,...values.map(p=>Math.abs(p[0]))),extentY=Math.max(100,...values.map(p=>Math.abs(p[1])));
     return {nodes,edges,positions:placed,fit:Math.min(1,350/extentX,215/extentY)};
   }
   // Notes reuse the global spatial layout with their own links only.
   const notePositions=organicLayout(nodes,edges.map(e=>e.status==='CANDIDATE'?{...e,status:'MENTION_CANDIDATE'}:e));
   const noteValues=[...notePositions.values()];
   const nx=Math.max(100,...noteValues.map(p=>Math.abs(p[0]))),ny=Math.max(100,...noteValues.map(p=>Math.abs(p[1])));
   return {nodes,edges,positions:notePositions,fit:Math.min(1,350/nx,215/ny)};
 },[data,kind,layers,noteCandidates,relationMode,relationFilters,showValues,domainFilter,scopeMode]);
 useEffect(()=>{
   if(kind!=='concept'||!data)return;
   const old=previousLayout.current.scope===scopeMode?previousLayout.current.positions:new Map();
   const present=new Set((data.nodes||[]).map(n=>n.id));
   const merged=new Map([...old].filter(([id])=>present.has(id)));
   for(const [id,pos] of layout.positions)merged.set(id,pos);
   previousLayout.current={scope:scopeMode,positions:merged};
 },[layout,kind,scopeMode,data]);
 const spatial=mode==='3D';
 const sphere=useMemo(()=>{
   if(!spatial)return null;
   const previous=kind==='concept'&&previousSphere.current.scope===scopeMode?previousSphere.current.positions:new Map();
   return sphericalLayout(layout.nodes,layout.edges,previous,kind==='concept');
 },[spatial,layout,scopeMode,kind]);
 useEffect(()=>{
   if(sphere&&data&&kind==='concept')previousSphere.current={scope:scopeMode,positions:sphere};
 },[sphere,data,scopeMode,kind]);
 const positions=spatial?sphere:layout.positions;
 const sphereRadius=spatial?Math.max(100,...[...positions.values()].map(p=>Math.hypot(...p))):100;
 const scale=(spatial?Math.min(1,220/sphereRadius):layout.fit)*zoom;
 const timed=kind==='concept'&&timeMode!=='space'&&eventTimes.length>0;
 const history=timed&&timeMode==='history';
 const eligible=useMemo(()=>{
   const edges=history?layout.edges.filter(e=>Number.isFinite(e.timestamp)&&e.timestamp<=at):layout.edges;
   const eventNodes=new Set(edges.flatMap(e=>[e.source,e.target]));
   const nodes=history?layout.nodes.filter(n=>eventNodes.has(n.id)):layout.nodes;
   return {nodes,edges,adj:graphAdjacency(nodes,edges)};
 },[history,layout,at]);
 const premises=useMemo(()=>{
   if(!showActivity||history||activity?.view!==scopeMode||activity?.chat!==scopeKey)
     return responsePremises([],null);
   const ids=new Set(eligible.nodes.map(n=>n.id));
   // An exact public premise may have its literal value hidden by default.
   // Highlight its visible source sense without manufacturing another edge.
   const values=new Set((data?.nodes||[]).filter(n=>n.kind==='relation_value').map(n=>n.id));
   const edges=[...eligible.edges];
   if(!showValues&&relationMode!=='abstract'){
     for(const e of data?.edges||[])if(e.origin==='public'&&ids.has(e.source)
       &&values.has(e.target)&&allowedRelation(e,relationMode,relationFilters))edges.push(e);
   }
   const result=responsePremises(edges,activity);
   result.nodes=new Set([...result.nodes].filter(id=>ids.has(id)));
   return result;
 },[eligible,activity,showActivity,history,scopeMode,scopeKey,data,showValues,relationMode,relationFilters]);
 const detail=useMemo(()=>{
   const nodes=kind==='concept'?detailNodes(eligible.nodes,eligible.adj,zoom,selected,premises.nodes):eligible.nodes;
   const ids=new Set(nodes.map(n=>n.id));
   return {nodes,edges:eligible.edges.filter(e=>ids.has(e.source)&&ids.has(e.target))};
 },[eligible,kind,zoom,selected,premises]);
 const degree=id=>eligible.adj.get(id)?.size||0;
 const shownEdges=detail.edges;
 function projectPoint(point){
   const v=[...point];
   const [x,y,z]=spatial?rotate(camera,v):v;
   const d=spatial?900/(900+Math.max(-450,Math.min(900,z*scale))):1;
   return [400+pan[0]+x*scale*d,260+pan[1]+y*scale*d,d,z];
 }
 const moving=kind==='concept'&&animate&&!reducedMotion;
 const pointFor=(id,drift)=>{
   const p=positions.get(id);if(!p)return null;
   const offset=drift?fluidOffset(id,phase,spatial):[0,0,0];
   return projectPoint(p.map((v,k)=>v+offset[k]));
 };
 // Project each visible node once per frame; edges use the same positions.
 const projected=detail.nodes.map(n=>[n,pointFor(n.id,moving)]).filter(([,p])=>p);
 const projectedById=new Map(projected.map(([n,p])=>[n.id,p]));
 function project(id){return projectedById.get(id)||pointFor(id,moving);}
 const radius=(n,p)=>cellRadius(degree(n.id),p[2],selected===n.id);
 const fontSize=p=>Math.max(8,Math.min(14,10.5*p[2]*Math.sqrt(zoom)));
 const visibleLabels=new Set(),occupied=[];
 // Stable, non-animated label collision geometry avoids flickering labels.
 const labelCandidates=detail.nodes.map(n=>[n,pointFor(n.id,false)]).filter(([,p])=>p);
 for(const [n,p] of labelCandidates.sort(([a,p],[b,q])=>
   Number(b.id===selected)-Number(a.id===selected)||Number(premises.nodes.has(b.id))-Number(premises.nodes.has(a.id))||degree(b.id)-degree(a.id)||q[2]-p[2])){
   const x=p[0]+(kind==='concept'?radius(n,p):7)+5,y=p[1],h=fontSize(p)+4;
   const w=Math.min(32,n.label.length)*fontSize(p)*.59+8;
   if(x<0||x>800||y<0||y>520)continue;
   if(n.id!==selected&&(visibleLabels.size>=Math.min(85,Math.ceil(12+zoom*22))||occupied.some(([ox,oy,ow,oh])=>Math.abs(y-oy)<(h+oh)/2+5&&x<ox+ow&&ox<x+w)))continue;
   occupied.push([x,y,w,h]);visibleLabels.add(n.id);
 }
 function center(id){const p=project(id);if(p)setPan(([x,y])=>[x+400-p[0],y+260-p[1]]);}
 const current=layout.nodes.find(n=>n.id===selected);
 const related=layout.edges.filter(e=>e.source===selected||e.target===selected);
 const labels=new Map(layout.nodes.map(n=>[n.id,n.label]));
 const diagnostic=data?.diagnostics||{},semantic=diagnostic.semantic||{},totals=data?.layers||{};
 const edgeColor=e=>kind==='notes'?(NOTE_STYLES[e.status]?.color||'#63b8cc'):RELATION_TYPES[relationType(e)].color;
 const nodeColor=n=>colorMode==='domain'&&kind==='concept'?domainColor(graphDomain(n)):LAYERS[n.layer]?.color||'#9ca3af';
 const domainCounts=Object.assign(Object.create(null),{'Biologia':0,'Abstrações':0,'Computação':0,'Mundo físico':0});
 for(const n of data?.nodes||[])if(n.kind!=='relation_value')domainCounts[graphDomain(n)]=(domainCounts[graphDomain(n)]||0)+1;
 const edgeCounts={};
 for(const e of data?.edges||[])edgeCounts[relationType(e)]=(edgeCounts[relationType(e)]||0)+1;
 return <div className={'bn-knowledge '+(kind==='concept'?'bn-concept-map':'bn-document-map')}>
   <header><div><h2>{kind==='notes'?'Mapa de notas':'Mapa de conceitos e abstrações'}</h2><small>{kind==='concept'?detail.nodes.length+' / '+eligible.nodes.length+' nós visíveis':layout.nodes.length+' nós'} · {kind==='concept'?shownEdges.length+' / '+eligible.edges.length+' relações':layout.edges.length+' relações'}{data?.truncated||(data?.nodes?.length||0)>500||(data?.edges?.length||0)>1500?' · recorte limitado':''}</small></div>
   <div className="bn-actions"><button aria-pressed={mode==='2D'&&timeMode==='space'} onClick={()=>{setMode('2D');setTimeMode('space');}}>2D</button><button aria-pressed={mode==='3D'&&timeMode==='space'} onClick={()=>{setMode('3D');setTimeMode('space');}}>3D</button><button onClick={()=>{setPan([0,0]);setZoom(1);setCamera(IDENTITY);}}>Centralizar</button><button onClick={load}>Atualizar</button></div></header>
   {kind==='concept'&&<section className="bn-map-controls" aria-label="Organização contínua da memória pública">
     <button type="button" disabled={!maintenance||maintenanceBusy||maintenance.stopping||kernel.bridge!=='pywebview'} aria-pressed={!!maintenance?.running} onClick={toggleMaintenance}>{maintenance?.stopping?'Pausando…':maintenance?.running?'Pausar conexões':'Iniciar conexões'}</button>
     <label><input type="checkbox" checked={allowResearch} disabled={!!maintenance?.running||!!maintenance?.stopping||maintenanceBusy} onChange={e=>setAllowResearch(e.target.checked)}/> Pesquisa online</label>
     <button type="button" aria-expanded={panel==='queue'} onClick={()=>togglePanel('queue')}>Fila ({maintenance?.queue?.filter(j=>j.status==='PENDING').length||0})</button>
     <span className="bn-map-status" role="status" title={maintenanceLabels[maintenance?.status]||'Indisponível'}>{maintenanceLabels[maintenance?.status]||'Indisponível'} · {maintenance?.counts?.added||0} novas · {maintenance?.counts?.learned||0} adquiridas</span>
     {showActivity&&!history&&activity?.view===scopeMode&&activity?.chat===scopeKey&&activity.status==='RECENT_RESPONSE_PREMISES'&&<span className="bn-map-status" title="Premissas selecionadas pela última resposta, não fatos verificados" style={{color:'#eec76e'}}>Resposta recente: {premises.found.size}/{activity.refs.length} unidades no recorte</span>}
     <button type="button" aria-expanded={panel==='metrics'} onClick={()=>togglePanel('metrics')}>Manutenção</button>
     <button type="button" aria-expanded={panel==='filters'} onClick={()=>togglePanel('filters')}>Filtros</button>
     {allowResearch&&maintenance?.research_available===false&&<small role="alert">Pesquisa automática desativada no Kernel. Ative com /pesquisa auto ligar antes de pesquisar.</small>}
     {maintenance?.research&&maintenance.status==='PUBLIC_SEED_REQUIRED'&&maintenance.research_available!==false&&<>
       <small>Sem relações públicas elegíveis. Adicione um tema público: a pesquisa seguirá das relações admitidas, sem usar conversas privadas.</small>
       <input className="bn-field" aria-label="Tema público inicial" value={studySeed} onChange={e=>setStudySeed(e.target.value)} placeholder="Ex.: Madeira"/>
       <button type="button" disabled={maintenanceBusy||!studySeed.trim()} onClick={()=>queueAction('enqueue')}>Pesquisar tema inicial</button>
     </>}
     {maintenanceError&&<span role="alert" className="bn-map-status">{maintenanceError}</span>}
   </section>}
   {kind!=='concept'&&<div className="bn-map-legend"><span className="bn-note-symbol"/> Documento salvo <span style={{color:NOTE_STYLES.EXPLICIT_LINK.color}}>━ Vínculo explícito</span><label><input type="checkbox" checked={noteCandidates} onChange={e=>setNoteCandidates(e.target.checked)}/><span>┄ Associações lexicais candidatas</span></label><small>Não representa conhecimento semântico aprendido.</small></div>}
   {error&&<p role="alert">{error}</p>}
   <div className="bn-graph-stage">
   <svg ref={stage} viewBox="0 0 800 520" role="img" aria-label="Mapa de relações reais"
     onContextMenu={e=>e.preventDefault()}
     onPointerDown={e=>{if(drag.current||![0,2].includes(e.button))return;
       const point=localPoint(e);setDragging(true);drag.current={id:e.pointerId,button:e.button,point,origin:point,
         node:e.target.closest('[data-map-node]')?.dataset.mapNode,moved:false};
       if(e.isTrusted)e.currentTarget.setPointerCapture(e.pointerId);}}
     onPointerMove={e=>{const d=drag.current;if(!d||d.id!==e.pointerId)return;
       const point=localPoint(e);
       if(!d.moved&&Math.hypot(point[0]-d.origin[0],point[1]-d.origin[1])<5)return;
       const previous=d.point;d.point=point;d.moved=true;
       if(spatial&&d.button===0)setCamera(v=>orbit(v,previous,point));
       else setPan(v=>[v[0]+point[0]-previous[0],v[1]+point[1]-previous[1]]);}}
     onPointerUp={e=>{const d=drag.current;if(d?.id!==e.pointerId)return;
       drag.current=null;setDragging(false);
       if(!d.moved&&d.button===0&&d.node){setPanel(null);setSelected(d.node);
         const now=performance.now();
         if(lastPick.current?.id===d.node&&now-lastPick.current.at<350){center(d.node);lastPick.current=null;}
         else lastPick.current={id:d.node,at:now};
       }else lastPick.current=null;}}
     onLostPointerCapture={()=>{drag.current=null;setDragging(false);}}
     onPointerCancel={()=>{drag.current=null;setDragging(false);lastPick.current=null;}}>
     {shownEdges.map((e,i)=>{const a=projectedById.get(e.source),b=projectedById.get(e.target);return a&&b?<line key={i} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={premises.matches.has(e)?'#eec76e':edgeColor(e)} strokeWidth={premises.matches.has(e)?2.6:e.layer==='abstraction'?2:1.2} strokeOpacity={premises.matches.has(e)?.95:selected?(e.source===selected||e.target===selected ? .95 : .08):.55} strokeDasharray={kind==='notes'?(e.status==='EXPLICIT_LINK'?undefined:'5 3'):relationType(e)==='stored'?undefined:relationType(e)==='mention'?'2 5':'5 3'}/>:null;})}
     {[...projected].sort((a,b)=>b[1][3]-a[1][3]).map(([n,p])=><g key={n.id} data-map-node={n.id} tabIndex={0} role="button" aria-label={n.label} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPanel(null);setSelected(n.id);}}} style={{cursor:'pointer'}}>
       {kind==='notes'?<rect x={p[0]-7} y={p[1]-9} width="14" height="18" rx="2" fill="#63b8cc" stroke={selected===n.id?'var(--text)':'#63b8cc'} strokeWidth={selected===n.id?2:1}/>:<>
         <circle cx={p[0]} cy={p[1]} r={radius(n,p)} fill={nodeColor(n)} fillOpacity={n.layer==='session'?.08:.21} stroke={selected===n.id?'var(--text)':nodeColor(n)} strokeOpacity={.8} strokeWidth={selected===n.id?2:1.2} strokeDasharray={n.layer==='derived'||n.layer==='abstraction'?'3 2':undefined}/>
         {premises.nodes.has(n.id)&&<circle cx={p[0]} cy={p[1]} r={radius(n,p)+4} fill="none" stroke="#eec76e" strokeWidth="1.6" pointerEvents="none"/>}
         <circle cx={p[0]-radius(n,p)*.17} cy={p[1]-radius(n,p)*.2} r={radius(n,p)*.38} fill={nodeColor(n)} fillOpacity={.65} pointerEvents="none"/>
         {(n.kind==='composition_candidate'||n.kind==='shared_facet_candidate'||n.layer==='abstraction')&&<circle cx={p[0]} cy={p[1]} r={radius(n,p)*.72} fill="none" stroke={nodeColor(n)} strokeOpacity=".38" strokeWidth=".75" pointerEvents="none"/>}
       </>}
       {(visibleLabels.has(n.id)||selected===n.id)&&<text className="bn-cell-label" x={p[0]+(kind==='concept'?radius(n,p):7)+5} y={p[1]+3} fontSize={fontSize(p)} opacity={kind==='concept'?labelOpacity(degree(n.id),zoom,p[2],selected===n.id):.9} fill="var(--text)" pointerEvents="none">{n.label.slice(0,32)}</text>}
       <title>{n.label}</title></g>)}
     {!layout.nodes.length&&<text x="400" y="260" textAnchor="middle" fill="var(--muted)">{error?'Leitura indisponível':data?.nodes?.length?(relationMode==='abstract'?'Nenhuma abstração ou associação no recorte selecionado':'Nenhum nó nas camadas selecionadas'):data?'Nenhum registro recuperado':'Carregando…'}</text>}
   </svg>
   {kind==='concept'&&panel&&<aside className="bn-map-drawer" aria-label={panel==='metrics'?'Detalhes da manutenção':panel==='queue'?'Fila de pesquisa':'Filtros do mapa'}>
     <div className="bn-map-drawer-close"><button type="button" aria-label="Fechar painel" onClick={()=>setPanel(null)}>Fechar ×</button></div>
     {panel==='queue'?<div className="bn-map-metrics">
       <strong>Fila de pesquisa pública</strong>
       <label>Professor local <select aria-label="Modo de aprendizagem da fila" className="bn-field" style={{background:'#16181d',color:'#f2f2f2',colorScheme:'dark'}} value={maintenance?.running||maintenance?.stopping?maintenance.teacher_mode||'economic':teacherMode} disabled={!!maintenance?.running||!!maintenance?.stopping||maintenanceBusy} onChange={e=>setTeacherMode(e.target.value)}><option value="economic">Econômico · sem LLM</option><option value="adaptive">Adaptativo · menos de 2 relações</option><option value="deep">Profundo · cada segmento da fila</option></select></label>
       <small>O professor usa o modelo local configurado; suas propostas permanecem não verificadas. Selecione antes de iniciar. Links: até 14.400 caracteres; estudo em segmentos. Limite de 32 tentativas neurais por sessão.</small>
       <small>Um tema ou link HTTPS público por linha. Ative Pesquisa online e Iniciar conexões para processar. Sem autenticação, PDFs ou páginas que dependam de JavaScript nesta versão.</small>
       <textarea aria-label="Temas e links da fila" rows={5} maxLength={16000} className="bn-field" style={{width:'100%',boxSizing:'border-box',resize:'vertical',background:'#16181d',color:'#f2f2f2',colorScheme:'dark',border:'1px solid #4a4d55',borderRadius:6,padding:'8px'}} value={studySeed} onChange={e=>setStudySeed(e.target.value)} placeholder={'Neurociência\nhttps://pt.wikipedia.org/wiki/Neur%C3%B3nio'}/>
       <div className="bn-map-controls"><button type="button" disabled={maintenanceBusy||!studySeed.trim()} onClick={()=>queueAction('enqueue')}>Adicionar à fila</button><button type="button" disabled={maintenanceBusy} onClick={()=>queueAction('clear_queue')}>Limpar pendentes</button></div>
       {maintenanceError&&<small role="alert">{maintenanceError}</small>}
       <small>{maintenance?.queue_persistent?'Fila e progresso salvos no HMEM. Após reiniciar, autorize novamente a pesquisa e inicie conexões para retomar.':'Persistência indisponível ou não confirmada.'}</small>{maintenance?.queue_error&&<small role="alert">Não foi possível recuperar ou salvar a fila. Pesquisa bloqueada para preservar o estado registrado.</small>}
       {(maintenance?.queue||[]).map(j=><div key={j.id} style={{borderBottom:'1px solid var(--edge)',padding:'6px 0',overflowWrap:'anywhere'}}><strong>{j.value}</strong><div>{queueLabels[j.status]||j.status} · {j.attempts} tentativa(s) · {j.added||0} relações novas {j.truncated?'· trecho limitado':''}</div>{j.text_chars!==undefined&&<small>{j.text_chars} caracteres · {j.sentences||0} frases · {j.candidates||0} candidatas · {j.filtered||0} filtradas</small>}{j.detail&&<div><small>{queueDetails[j.detail]||j.detail}</small></div>}{j.segments_total!==undefined&&<div><small>Segmentos: {j.segments_done}/{j.segments_total} · {j.study_chars} caracteres planejados de {j.text_chars}</small></div>}{j.teacher_status&&<small>Professor: {j.teacher_status==='TEACHER_INTERRUPTED'?'Interrompido antes de concluir':j.teacher_status} · {j.teacher_model||'modelo não confirmado'} · {j.teacher_candidates||0} propostas · {j.teacher_added||0} incorporadas</small>}</div>)}
     </div>:panel==='metrics'?<div className="bn-map-metrics">     <span>{maintenanceLabels[maintenance?.status]||'Indisponível'} · {maintenance?.level==='normal'?'Normal':'Reduzido'} · {maintenance?.counts?.added||0} conexões novas · {maintenance?.counts?.pruned||0} podadas · {maintenance?.counts?.duplicates||0} redundâncias evitadas · {maintenance?.counts?.learned||0} relações adquiridas</span>
     <small>Unidades examinadas: {maintenance?.counts?.scanned||0} · elegíveis: {maintenance?.counts?.eligible||0} · categorias examinadas: {maintenance?.counts?.categories||0} · hipóteses de transferência: {maintenance?.counts?.experiments||0} · pesquisas: {maintenance?.counts?.searches||0} · investigações concluídas: {maintenance?.counts?.reviews||0} · trechos relacionados: {maintenance?.counts?.review_mentions||0} · sem correspondência: {maintenance?.counts?.review_no_match||0} · falhas de consulta: {maintenance?.counts?.network_errors||0}. {!maintenance?.research&&maintenance?.running?'Pesquisa externa desligada.':''}</small>
     {maintenance?.token_cache&&<div style={{display:'flex',gap:10,flexWrap:'wrap',width:'100%'}}>
       <small>Cache FHRR na última revisão: {(maintenance.token_cache.after_payload_bytes/1048576).toFixed(2)} MiB / {(maintenance.token_cache.target_bytes/1048576).toFixed(0)} MiB de alvo · {maintenance.counts?.cache_evicted||0} vetores regeneráveis retirados · {((maintenance.counts?.cache_released_bytes||0)/1048576).toFixed(2)} MiB de payload liberado acumulado.</small>
       {maintenance.token_cache.codec_comparison&&<small>Última comparação harmônica (sombra): {maintenance.token_cache.codec_comparison.codec==='harmonic'?'candidata compressível':'mantida representação bruta'} · {(maintenance.token_cache.codec_comparison.original_payload_bytes/1024).toFixed(1)} → {(maintenance.token_cache.codec_comparison.candidate_payload_bytes/1024).toFixed(1)} KiB · não aplicada ao cache.</small>}
       <small>Não é RAM total do processo; vetores podem ser regenerados e o cache voltar a crescer durante uso.</small>
     </div>}
     <small>Somente fontes públicas; preserva as originais. Pesquisa opcional na Wikipédia; execução local continua com a janela minimizada, até pausar ou fechar a BRAINNET.</small>
     {!!maintenance?.events?.length&&<details><summary>Trilha de manutenção</summary>{maintenance.events.slice().reverse().map((ev,i)=><div key={i}><time>{new Date(ev.at*1000).toLocaleTimeString()}</time> · {maintenanceLabels[ev.status]||ev.status}</div>)}</details>}
</div>:<div className="bn-map-settings">
     <div className="bn-map-drawer-heading"><strong>Filtros e configurações</strong><small>{layers.length}/{Object.keys(LAYERS).length} camadas · {relationFilters.length}/{Object.keys(RELATION_TYPES).length} tipos de relação{domainFilter?' · '+domainFilter:''}</small></div>
     <div className="bn-map-settings-body">
     <div className="bn-map-controls"><label>Escopo <select value={scopeMode} onChange={e=>{setData(null);setDomainFilter('');setScopeMode(e.target.value);}}><option value="archive">Conversas salvas e sessão ativa</option><option value="semantic_public">Memória semântica pública</option><option value="active_chat">Somente conversa ativa</option></select></label><small>Camadas de memória e domínios são dimensões distintas.</small></div>
     <div className="bn-map-legend">{Object.entries(LAYERS).map(([id,s])=><label key={id} style={{'--layer-color':s.color}}><input type="checkbox" checked={layers.includes(id)} onChange={e=>setLayers(old=>e.target.checked?[...old,id]:old.filter(v=>v!==id))}/><span className={'bn-layer-dot bn-layer-'+id}/><span>{s.name} <b>{totals[id]??0}</b></span></label>)}</div>
     <div className="bn-map-controls">
       <label>Tempo <select value={timeMode} onChange={e=>setTimeMode(e.target.value)}><option value="space">Espacial</option><option value="history">Reconstrução</option></select></label>
       {timeMode!=='space'&&(eventTimes.length?<><input aria-label="Evento de referência" type="range" min="0" max={eventTimes.length-1} value={Math.max(0,eventTimes.indexOf(at))} onChange={e=>setTimeIndex(+e.target.value)}/><time>{new Date(at*1000).toLocaleString()}</time></>:<small>Sem eventos datados no recorte.</small>)}
     </div>
     <div className="bn-map-controls" role="group" aria-label="Modo de relações">
       {[['direct','Relações diretas'],['abstract','Abstrações'],['integrated','Integrado']].map(([id,label])=><button key={id} aria-pressed={relationMode===id} onClick={()=>{setRelationMode(id);setSelected(null);}}>{label}</button>)}
       <label><input type="checkbox" checked={showValues} onChange={e=>setShowValues(e.target.checked)}/> Valores e atributos</label>
       <label>Cores <select value={colorMode} onChange={e=>setColorMode(e.target.value)}><option value="domain">Domínios</option><option value="layer">Origem da memória</option></select></label>
       <label>Domínio <select value={domainFilter} onChange={e=>{setDomainFilter(e.target.value);setSelected(null);}}><option value="">Todos</option>{Object.keys(domainCounts).sort().map(d=><option key={d} disabled={!domainCounts[d]}>{d}</option>)}</select></label>
     </div>
     <div className="bn-map-legend" aria-label="Tipos de relação">{Object.entries(RELATION_TYPES).map(([id,s])=><label key={id} title={s.description}><input type="checkbox" checked={relationFilters.includes(id)} onChange={e=>setRelationFilters(old=>e.target.checked?[...old,id]:old.filter(v=>v!==id))}/><span style={{color:s.color}}>{id==='stored'?'━':'┄'}</span><span>{s.label} <b>{edgeCounts[id]||0}</b></span></label>)}</div>
     <div className="bn-map-legend" aria-label="Domínios aprendidos">{Object.entries(domainCounts).sort(([a],[b])=>a.localeCompare(b)).map(([d,n])=><button key={d} aria-pressed={domainFilter===d} disabled={!n} onClick={()=>{setDomainFilter(old=>old===d?'':d);setSelected(null);}} title="Focar domínio e seus vizinhos"><span style={{color:domainColor(d)}}>●</span> {d} · {n}</button>)}</div>
     <div className="bn-map-controls"><label><input type="checkbox" checked={showActivity} onChange={e=>setShowActivity(e.target.checked)}/> Destacar premissas da resposta recente</label><small>Contorno dourado: unidade utilizada na rota de resposta; não equivale a fato verificado. Dura até 45 segundos e respeita o escopo e os filtros. A reconstrução histórica não mostra atividade recente.</small></div>
     <div className="bn-map-controls"><label><input type="checkbox" checked={animate&&!reducedMotion} disabled={reducedMotion} onChange={e=>setAnimate(e.target.checked)}/> Movimento celular</label>{reducedMotion&&<small>Movimento reduzido pelo sistema.</small>}<small>Zoom revela nós; o tamanho representa vizinhos distintos no recorte.</small></div>
     <small>Domínios são propostas presentes nas fontes estudadas; sem evidência ficam sem atribuição. Valores ocultos por padrão. As cores dos nós não equivalem aos tipos de aresta.</small>
     <small>Relações armazenadas e composições registradas não equivalem a fatos validados. Sentidos públicos por fonte são provisórios; identidades de conversas distintas permanecem separadas.</small>
     <details className="bn-map-diagnostics" open={data&&!data.nodes.length?true:undefined}><summary>Diagnóstico de aquisição e armazenamento</summary>
       <div>Interface: mapa 2D/3D · Perfil: {diagnostic.runtime_profile||'experimental'}</div>
       {diagnostic.hmem_path&&<div>H-MEM: {diagnostic.hmem_path}</div>}
       {diagnostic.pdag_path&&<div>P-DAG: {diagnostic.pdag_path}</div>}
       <div>Conversas consultadas: {diagnostic.scopes_scanned??'—'} · H-MEM: {diagnostic.hmem_state?.join(', ')||'—'} · Arquivo P-DAG: {diagnostic.pdag_file_exists===undefined?'—':diagnostic.pdag_file_exists?'encontrado':'não encontrado'}</div>
       <div>Candidatos na RAM (toda a sessão): {diagnostic.session_candidates??'—'} · Unidades adicionadas nesta sessão: {diagnostic.durable_units_added_session??'—'} · Fatos promovidos: {diagnostic.facts_promoted??'—'}</div>
       <div>Última extração: {semantic.last||'—'}</div>
       {!!diagnostic.association_source_errors&&<div>Fontes não utilizadas em indícios por falha de integridade: {diagnostic.association_source_errors}</div>}
       {!!semantic.counts&&<div>{Object.entries(semantic.counts).map(([k,v])=><span key={k} className="bn-map-counter">{k}: {v} </span>)}</div>}
       {diagnostic.warnings?.map(w=><div key={w} role="status">{w}</div>)}
       {data&&!data.nodes.length&&<p>Nenhum registro foi recuperado das fontes consultadas. A ausência pode ser falta de aquisição, banco ausente ou recorte de escopo. O mapa não cria conceitos artificiais.</p>}
     </details>
     </div>
   </div>}
   </aside>}
   {current&&!panel&&<aside className="bn-graph-detail"><button type="button" aria-label="Fechar detalhes do conceito" onClick={()=>setSelected(null)}>Fechar ×</button><strong>{current.label}</strong>{kind==='concept'&&<><small>{LAYERS[current.layer]?.name||current.kind} · {current.status}</small><small>Domínio: {graphDomain(current)}</small>{current.definition&&<p>{current.definition}</p>}{!!current.category_candidates?.length&&<small>Categorias propostas pelas fontes: {current.category_candidates.join(' · ')}</small>}{current.chat_scope&&<small>Escopo: {current.chat_scope===scopeKey?'conversa ativa':'outra conversa'}</small>}</>}{kind==='notes'&&<button onClick={()=>onOpen?.(current.id)}>Abrir nota</button>}<small>{related.length} relações</small>{related.slice(0,30).map((e,i)=><div key={i}><b>{labels.get(e.source)} → {labels.get(e.target)}</b><small>{e.label} · {e.status}{e.source_label?' · '+e.source_label:''}</small>{e.reference&&<small>{e.reference}</small>}{e.evidence&&<blockquote>{e.evidence}</blockquote>}{e.target_reference&&<small>{e.target_reference}</small>}{e.target_evidence&&<blockquote>{e.target_evidence}</blockquote>}{Number.isFinite(e.fhrr)&&<small>FHRR {e.fhrr.toFixed(3)} · GHRR {e.ghrr.toFixed(3)} (scores brutos)</small>}{e.origin&&<small>Origem: {e.origin}</small>}{e.test&&<p>{e.test}</p>}{e.status==='COMPOSITION_QUESTION'&&<small>Hipótese de projeto, não uma propriedade comprovada.</small>}{e.investigation&&<div><small>{e.investigation.status==='CO_MENTION_UNVERIFIED'?'Investigação: ambos os termos encontrados no mesmo trecho de outra fonte; não comprova a hipótese.':'Investigação: nenhuma correspondência nos trechos consultados; não refuta a hipótese.'}</small>{e.investigation.reference&&<small>{e.investigation.title} · {e.investigation.reference}</small>}{e.investigation.evidence&&<blockquote>{e.investigation.evidence}</blockquote>}</div>}{e.status==='CANDIDATE'&&<><small>Termos: {e.terms?.join(', ')}</small><button onClick={async()=>{try{const src=layout.nodes.find(n=>n.id===e.source);const r=await kernel.call('workspace_notes_link',e.source,e.target,src?.revision);if(!r?.ok)throw Error(r?.error||'Vínculo indisponível');await load();}catch(err){setError(String(err.message||err));}}}>Confirmar vínculo</button></>}</div>)}</aside>}
   </div><small>Esquerdo: {spatial?'girar':'mover'} · direito: deslocar · roda: zoom · duplo clique: centralizar. {kind==='concept'?'Tamanho: grau · zoom: nível de detalhe · proximidade: relações e vizinhos comuns. Movimento apenas visual.':'Posições aproximam restrições do grafo.'}</small>
 </div>;
}
