// Pure, bounded graph projection. No synthetic edges or domain inference.
export const RELATION_TYPES={
 experiment:{label:'Hipótese de transferência',color:'#f28a9e',description:'Pergunta de combinação funcional com duas premissas; não é fato nem analogia confirmada.'},
 stored:{label:'Relação armazenada',color:'#38bda7',description:'Proposição ou estrutura registrada na memória; não implica verdade verificada.'},
 mention:{label:'Menção textual',color:'#c48ceb',description:'Um conceito aparece no texto da fonte de outro.'},
 analogy:{label:'Analogia candidata',color:'#e7ae55',description:'Compartilhamento de papéis funcionais ou estruturais propostos.'},
 neighbor:{label:'Vizinhança semântica candidata',color:'#819df8',description:'Outras propriedades propostas em comum.'},
 abstract:{label:'Abstração candidata',color:'#bd8af4',description:'Papel e valor compartilhados por fontes distintas; hipótese, não identidade.'},
 target:{label:'Alvo relacional candidato',color:'#69c6bc',description:'Objeto de relação armazenada coincide com uma identidade lexical única; sentido ainda não verificado.'}
};
export function relationType(e){
 if(e.status==='COMPOSITION_QUESTION')return 'experiment';
 if(e.status==='MENTION_CANDIDATE')return 'mention';
 if(e.status==='ANALOGY_CANDIDATE')return 'analogy';
 if(e.status==='SEMANTIC_NEIGHBOR_CANDIDATE')return 'neighbor';
 if(e.status==='SHARED_FACET_CANDIDATE'||e.layer==='abstraction')return 'abstract';
 if(e.status==='RELATION_TARGET_CANDIDATE')return 'target';
 return 'stored';
}
export function allowedRelation(e,mode,enabled){
 const type=relationType(e);
 if(!enabled.includes(type))return false;
 if(mode==='direct')return ['stored','mention','target'].includes(type);
 if(mode==='abstract')return ['analogy','neighbor','abstract','experiment'].includes(type);
 return true;
}
export function graphDomain(n){
 if(n.kind==='shared_facet_candidate'||n.kind==='composition_candidate'||n.layer==='abstraction')return 'Abstrações';
 const domains=Array.isArray(n.domains)?n.domains.filter(d=>typeof d==='string'&&d.trim()):[];
 if(domains.length!==1)return 'Sem domínio atribuído';
 const d=domains[0].trim();
 return d[0].toLocaleUpperCase('pt-BR')+d.slice(1);
}
function hash(s){let h=2166136261;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619);}return h>>>0;}
const PALETTE=['#38bda7','#819df8','#e7ae55','#e879a8','#60b5d5','#a1cf78','#d9a6ef','#e6b980'];
export function domainColor(domain){
 const key=domain.toLocaleLowerCase('pt-BR');
 if(key==='abstrações')return '#bd8af4';
 if(key==='sem domínio atribuído')return '#9ca3af';
 if(key==='biologia')return '#38bda7';
 if(key==='computação')return '#819df8';
 if(key==='mundo físico')return '#e7ae55';
 return PALETTE[hash(key)%PALETTE.length];
}

// Distinct neighbors, not the number of repeated evidence records.
export function graphAdjacency(nodes,edges){
 const adj=new Map(nodes.map(n=>[n.id,new Set()]));
 for(const e of edges){
   if(e.source===e.target||!adj.has(e.source)||!adj.has(e.target))continue;
   adj.get(e.source).add(e.target);adj.get(e.target).add(e.source);
 }
 return adj;
}
// This is a layout-only affinity, not a learned relation. Numeric indices
// avoid collisions between IDs that themselves contain punctuation.
export function sharedAffinity(ids,edges){
 const adj=graphAdjacency(ids.map(id=>({id})),edges),index=new Map(ids.map((id,i)=>[id,i]));
 const pairs=new Map();
 for(const ns of adj.values()){
   const neighbors=[...ns].map(id=>index.get(id)).sort((a,b)=>a-b);
   for(let i=0;i<neighbors.length;i++)for(let j=i+1;j<neighbors.length;j++){
     const a=neighbors[i],b=neighbors[j],key=a*ids.length+b;
     pairs.set(key,(pairs.get(key)||0)+1);
   }
 }
 const ranked=[...pairs].map(([key,count])=>{
   const a=Math.floor(key/ids.length),b=key%ids.length;
   const similarity=count/Math.sqrt(adj.get(ids[a]).size*adj.get(ids[b]).size);
   return {a,b,count,similarity};
 }).sort((a,b)=>b.count-a.count||b.similarity-a.similarity||a.a-b.a||a.b-b.b);
 // At most six affinity springs per node; direct edges remain untouched.
 const used=new Map(),out=[];
 for(const row of ranked){
   if((used.get(row.a)||0)>=6||(used.get(row.b)||0)>=6)continue;
   used.set(row.a,(used.get(row.a)||0)+1);used.set(row.b,(used.get(row.b)||0)+1);
   out.push({...row,target:8+24/(1+row.count),
             strength:Math.min(.16,.008+.012*row.count+.035*row.similarity)});
 }
 return out;
}
// Relax affinity after the direct-edge equilibrium. Strong shared pairs
// are handled last per sweep so weaker, competing pairs do not dominate.
// On the sphere retain each radius; only angular position is adjusted.
function relaxShared(pts,affinities,dimensions){
 const ordered=[...affinities].sort((a,b)=>a.strength-b.strength||a.count-b.count||a.a-b.a||a.b-b.b);
 for(let step=0;step<4;step++)for(const {a,b,target,strength} of ordered){
   const delta=Array.from({length:dimensions},(_,k)=>pts[b][k]-pts[a][k]);
   const d=Math.hypot(...delta);
   if(d<=target||d<1e-9)continue;
   const move=Math.min(18,(d-target)*strength)/d;
   const ra=dimensions===3?Math.hypot(...pts[a]):1;
   const rb=dimensions===3?Math.hypot(...pts[b]):1;
   for(let k=0;k<dimensions;k++){pts[a][k]+=delta[k]*move;pts[b][k]-=delta[k]*move;}
   if(dimensions===3){
     for(const [i,r] of [[a,ra],[b,rb]]){
       const len=Math.hypot(...pts[i]);
       if(len>1e-9)pts[i]=pts[i].map(v=>v*r/len);
     }
   }
 }
}
export function cellRadius(degree,depth=1,selected=false){
 return (5.5+Math.min(14,2.3*Math.sqrt(Math.max(0,degree)))+(selected?2:0))*Math.max(.5,Math.min(1.65,depth));
}
export function labelOpacity(degree,zoom,depth=1,selected=false){
 if(selected)return 1;
 return Math.min(.88,Math.max(.16,(.32+.12*Math.log2(1+Math.max(0,degree)))*Math.sqrt(zoom)*Math.min(1.2,depth)));
}
// Nested budgets when zoom increases; keep selection at the head.
// LOD hides view elements, never mutates graph or drops memory.
export function detailNodes(nodes,adj,zoom,selected,active=new Set()){
 const neighbors=adj.get(selected)||new Set();
 const budget=Math.min(nodes.length,Math.max(8,Math.ceil(nodes.length*Math.min(1,Math.max(.12,.44*zoom)))));
 const ranked=[...nodes].sort((a,b)=>Number(b.id===selected)-Number(a.id===selected)
   ||Number(active.has(b.id))-Number(active.has(a.id))
   ||Number(neighbors.has(b.id))-Number(neighbors.has(a.id))
   ||(adj.get(b.id)?.size||0)-(adj.get(a.id)?.size||0)||a.id.localeCompare(b.id));
 return ranked.slice(0,budget);
}
export function fluidOffset(id,t,spatial){
 const phase=hash(id+'fluid')/4294967296*Math.PI*2;
 const second=hash(id+'float')/4294967296*Math.PI*2;
 const amplitude=1.8+hash(id+'amplitude')/4294967296*2.2;
 return [amplitude*Math.sin(t*.55+phase),amplitude*Math.cos(t*.43+second),
         spatial?amplitude*.6*Math.sin(t*.37+phase+second):0];
}

export function organicLayout(nodes,edges,previous=new Map(),useAffinity=false){
 const ordered=[...nodes].sort((a,b)=>a.id.localeCompare(b.id));
 const ids=ordered.map(n=>n.id),index=new Map(ids.map((id,i)=>[id,i]));
 const size=Math.max(110,Math.sqrt(ids.length)*43);
 // One global cloud, not one grid cell per component. Stable identity seed.
 const pts=ids.map(id=>{
   const old=previous.get(id);
   if(old&&old.every(Number.isFinite))return [...old];
   const a=(hash(id+'angle')/4294967296)*Math.PI*2;
   const r=size*Math.sqrt(.08+.92*hash(id+'radius')/4294967296);
   return [Math.cos(a)*r,Math.sin(a)*r,(hash(id+'depth')/4294967296-.5)*size*.7];
 });
 const links=edges.map(e=>[index.get(e.source),index.get(e.target),e]).filter(([a,b])=>a!==undefined&&b!==undefined&&a!==b);
 // Collapse parallel springs only for layout; preserve all evidential edges.
 const springs=new Map();
 for(const [a,b,e] of links){
   const type=relationType(e),weight=Math.max(0,Math.min(1,Number(e.weight)||0));
   const spec=type==='mention'?[125,.018]:type==='analogy'||type==='neighbor'?[90-30*weight,.045+.045*weight]:type==='abstract'?[64,.065]:[72,.065];
   const key=a<b?a+':'+b:b+':'+a,old=springs.get(key);
   if(!old||spec[1]>old[3])springs.set(key,[a,b,...spec]);
 }
 const affinities=useAffinity?sharedAffinity(ids,edges):[];
 const steps=ids.length>250?48:ids.length>100?80:140;
 for(let step=0;step<steps;step++){
   const force=pts.map(p=>[-p[0]*.005,-p[1]*.005]);
   for(let i=0;i<pts.length;i++)for(let j=i+1;j<pts.length;j++){
     let dx=pts[j][0]-pts[i][0],dy=pts[j][1]-pts[i][1];
     if(Math.abs(dx)+Math.abs(dy)<.01){dx=1;dy=(j%2?1:-1);}
     const d=Math.max(1,Math.hypot(dx,dy));
     const f=2000/(d*d+100);
     force[i][0]-=dx/d*f;force[i][1]-=dy/d*f;
     force[j][0]+=dx/d*f;force[j][1]+=dy/d*f;
   }
   for(const [a,b,target,k] of springs.values()){
     const dx=pts[b][0]-pts[a][0],dy=pts[b][1]-pts[a][1],d=Math.max(1,Math.hypot(dx,dy));
     const s=(d-target)*k/d;
     force[a][0]+=dx*s;force[a][1]+=dy*s;force[b][0]-=dx*s;force[b][1]-=dy*s;
   }
   const cooling=.25+.75*(1-step/steps);
   pts.forEach((p,i)=>{p[0]+=cooling*Math.max(-18,Math.min(18,force[i][0]));p[1]+=cooling*Math.max(-18,Math.min(18,force[i][1]));});
 }
 relaxShared(pts,affinities,2);
 return new Map(ids.map((id,i)=>[id,pts[i]]));
}

// A distinct three-dimensional layout. Deterministic spherical shell seed,
// three-axis repulsion and springs, radial restoring force. No inferred edges.
export function sphericalLayout(nodes,edges,previous=new Map(),useAffinity=false){
 const ids=[...nodes].map(n=>n.id).sort((a,b)=>a.localeCompare(b));
 const index=new Map(ids.map((id,i)=>[id,i])),count=ids.length;
 const radius=Math.max(120,Math.sqrt(count)*37);
 const golden=Math.PI*(3-Math.sqrt(5));
 const pts=ids.map((id,i)=>{
   const old=previous.get(id);
   if(old?.length===3&&old.every(Number.isFinite)&&Math.hypot(...old)>1)return [...old];
   const z=1-2*(i+.5)/count,phi=i*golden,xy=Math.sqrt(Math.max(0,1-z*z));
   return [radius*xy*Math.cos(phi),radius*xy*Math.sin(phi),radius*z];
 });
 const springs=new Map();
 for(const e of edges){
   const a=index.get(e.source),b=index.get(e.target);
   if(a===undefined||b===undefined||a===b)continue;
   const key=a<b?a+':'+b:b+':'+a,type=relationType(e);
   const strength=type==='mention'?.012:type==='experiment'?.024:.035;
   const old=springs.get(key);
   if(!old||strength>old[2])springs.set(key,[a,b,strength]);
 }
 const affinities=useAffinity?sharedAffinity(ids,edges):[];
 const steps=count>250?32:count>100?54:100;
 for(let step=0;step<steps;step++){
   const force=pts.map(()=>[0,0,0]);
   for(let i=0;i<count;i++)for(let j=i+1;j<count;j++){
     let d=pts[j].map((v,k)=>v-pts[i][k]);
     if(Math.hypot(...d)<.01)d=[1,j%2?1:-1,.5];
     const len=Math.max(1,Math.hypot(...d)),f=3000/(len*len+100)/len;
     for(let k=0;k<3;k++){force[i][k]-=d[k]*f;force[j][k]+=d[k]*f;}
   }
   for(const [a,b,k] of springs.values()){
     const d=pts[b].map((v,i)=>v-pts[a][i]),len=Math.max(1,Math.hypot(...d));
     const target=Math.min(100,radius*.55),s=(len-target)*k/len;
     for(let i=0;i<3;i++){force[a][i]+=d[i]*s;force[b][i]-=d[i]*s;}
   }
   const cooling=.18+.82*(1-step/steps);
   for(let i=0;i<count;i++){
     const p=pts[i],len=Math.max(1,Math.hypot(...p)),normal=p.map(v=>v/len);
     // Tangential forces preserve spherical distribution; bounded radial
     // depth varies with links rather than flattening onto a fixed Z plane.
     const radial=force[i].reduce((s,v,k)=>s+v*normal[k],0);
     const next=p.map((v,k)=>v+cooling*Math.max(-12,Math.min(12,force[i][k]-radial*normal[k]+(.06*(radius-len)+radial*.15)*normal[k])));
     const norm=Math.hypot(...next)||1;
     const bounded=Math.max(radius*.78,Math.min(radius*1.08,norm));
     pts[i]=next.map(v=>v*bounded/norm);
   }
 }
 relaxShared(pts,affinities,3);
 return new Map(ids.map((id,i)=>[id,pts[i]]));
}

// Match only original stored relation edges, never an inferred edge or label.
// Public IDs are source-specific; private IDs require the exact chat scope.
export function responsePremises(edges,receipt){
 const units=new Set((receipt?.refs||[]).filter(r=>r.state==='RESPONSE_PREMISE')
   .map(r=>JSON.stringify([r.scope,r.unit_id])));
 const matches=new Set(),nodes=new Set(),found=new Set();
 if(receipt?.schema!=='OC.map.1'||receipt.status!=='RECENT_RESPONSE_PREMISES')return {matches,nodes,found};
 for(const e of edges){
   if(e.status!=='PROPOSED'||e.event_kind!=='SOURCE_STORED'||!e.evidence_id)continue;
   const scope=e.origin==='public'&&!e.chat_scope?'semantic-public':
      e.origin==='document'?e.chat_scope:null;
   if(!scope)continue;
   const key=JSON.stringify([scope,e.evidence_id]);
   if(!units.has(key))continue;
   matches.add(e);nodes.add(e.source);nodes.add(e.target);found.add(key);
 }
 return {matches,nodes,found};
}
