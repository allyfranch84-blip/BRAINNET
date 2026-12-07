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
export function organicLayout(nodes,edges,previous=new Map()){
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
 return new Map(ids.map((id,i)=>[id,pts[i]]));
}

// A distinct three-dimensional layout. Deterministic spherical shell seed,
// three-axis repulsion and springs, radial restoring force. No inferred edges.
export function sphericalLayout(nodes,edges,previous=new Map()){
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
 return new Map(ids.map((id,i)=>[id,pts[i]]));
}
