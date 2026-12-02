import React,{useEffect,useRef,useState} from 'react';
const palette={button:'#38bdf8',textbox:'#a78bfa',searchbox:'#a78bfa',link:'#2dd4bf',combobox:'#f59e0b'};
export default function PerceptionMap({fusion,kernel,tabId}){
 const [result,setResult]=useState(null),[point,setPoint]=useState(null);
 const serial=useRef(0),id=fusion?.capture_id;
 useEffect(()=>{serial.current++;setResult(null);setPoint(null);return()=>{serial.current++;};},[id]);
 const ready=!!id&&fusion.width>0&&fusion.height>0&&Array.isArray(fusion.controls);
 const select=async e=>{
  if(!ready)return;
  const b=e.currentTarget.getBoundingClientRect();
  const x=(e.clientX-b.left)/b.width*fusion.width,y=(e.clientY-b.top)/b.height*fusion.height;
  if(x<0||y<0||x>=fusion.width||y>=fusion.height)return;
  const seq=++serial.current;setPoint([x,y]);
  try{const r=await kernel.call('browser_tab','hit_test_sample',tabId,{capture_id:id,x,y});
    if(seq===serial.current)setResult(r);
  }catch{if(seq===serial.current)setResult({ok:false,error:'Consulta indisponível.'});}
 };
 return <section className="bn-perception-map">
   <div><strong>Mapa de controles observados</strong><small>Abra o mapa antes de observar: mudar o tamanho invalida a amostra. Clique no mapa para inspecionar, nunca para atuar.</small></div>
   <div className="bn-perception-map-body">
    {ready?<svg viewBox={'0 0 '+fusion.width+' '+fusion.height} preserveAspectRatio="none" role="img" aria-label="Mapa de retângulos DOM da captura" onClick={select}>
      <rect width={fusion.width} height={fusion.height} fill="rgba(128,128,128,.08)"/>
      {fusion.controls.map(c=><rect key={c.id} x={c.rect[0]} y={c.rect[1]} width={c.rect[2]-c.rect[0]} height={c.rect[3]-c.rect[1]} fill={palette[c.role]||'#94a3b8'} fillOpacity=".2" stroke={palette[c.role]||'#94a3b8'} vectorEffect="non-scaling-stroke" strokeDasharray={c.center_hit?'none':'4 3'}><title>{c.role}: {c.name||'sem rótulo'}</title></rect>)}
      {point&&<circle cx={point[0]} cy={point[1]} r={Math.max(5,fusion.width/100)} fill="#f59e0b" pointerEvents="none"/>}
    </svg>:<div>Sem amostra válida. Use Observar página com o mapa aberto.</div>}
    <div className="bn-perception-map-detail" aria-live="polite">
      {ready?<small>{fusion.controls.length} controles · {fusion.scroll_regions_count} regiões de rolagem</small>:null}
      {result?.ok?<><strong>{result.status}</strong>{result.candidates.map(c=><div key={c.id}>{c.role} · {c.name||'sem rótulo'} · {c.enabled?'habilitado':'desabilitado'} · {c.center_hit?'centro observado':'centro incerto'}</div>)}</>:result?<small>{result.error}</small>:<small>Selecione um ponto.</small>}
      <small>Instantâneo histórico; não comprova função, oclusão total ou autorização.</small>
    </div>
   </div>
 </section>;
}
