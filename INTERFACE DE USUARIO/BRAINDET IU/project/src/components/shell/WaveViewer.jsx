import React, {useEffect, useMemo, useRef, useState} from 'react';
import './waveViewer.css';
import WaveField3D from './WaveField3D.jsx';
import {catalog,buildActivity,buildSignals} from './kernelWaveModel.mjs';
const temporalNames={spatial:'Espaço / cursor',windows:'Janelas',uia:'UIA',visual_roi:'Visão ROI',microphone:'Microfone',audio_output:'Saída de áudio',motor:'Motor',moac:'Memória MOAC',situation:'Memória situacional',hmem_recall:'HMEM · recuperação',hmem_record:'HMEM · registro',pdag_recall:'P-DAG · recuperação',pdag_update:'P-DAG · atualização'};
function MeasuredSignals({snapshot}){
 const signals=buildSignals(snapshot);
 return <section className="bn-wave-timeline"><h3>Sinais medidos · últimos 30 s</h3><small>Pontos reais por amostra; lacunas não são preenchidas com zeros. Escalas independentes.</small>
 {signals.map(s=><article key={s.key} style={{marginTop:10}}><b style={{fontSize:12}}>{s.label}</b>{s.points.length?<svg viewBox="0 0 600 76" role="img" aria-label={s.label}><line x1="30" y1="56" x2="580" y2="56" stroke="#53617b"/><line x1="30" y1="8" x2="30" y2="56" stroke="#53617b"/><text x="2" y="12" fill="#aab5d4" fontSize="10">{s.unit==='%'?'100%':s.max}</text><text x="8" y="56" fill="#aab5d4" fontSize="10">0</text>{s.points.map((p,i)=><circle key={p.sequence??i} cx={580-p.age_ms/30000*550} cy={56-p.value/s.max*48} r="3.5" fill={s.source==='visual_roi'?'#44d7aa':'#e98cdb'}><title>{p.status} · {s.unit==='%'?(p.value*100).toFixed(1)+'%':p.value.toFixed(3)+' '+s.unit} · {Math.round(p.age_ms)} ms atrás</title></circle>)}<text x="30" y="72" fill="#aab5d4" fontSize="10">−30 s</text><text x="550" y="72" fill="#aab5d4" fontSize="10">agora</text></svg>:<p style={{fontSize:11}}>Sem amostra de métrica autorizada nesta janela.</p>}</article>)}
 </section>;
}
function TemporalPresent({snapshot}){
 const t=snapshot?.temporal;
 if(t?.schema!=='waves.temporal.v1')return <p>Presente temporal indisponível neste Kernel.</p>;
 const ms=n=>Number.isFinite(n)?Math.round(n)+' ms':'—';
 return <section className="bn-wave-timeline"><header><div><h3>Presente perceptivo · recibos reais</h3><small>Intervalos monotônicos do host; não sincronismo físico de dispositivos.</small></div><span>seq {t.sequence}</span></header>
 <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(155px,1fr))',gap:8,marginTop:10}}>
 {Object.entries(temporalNames).map(([key,name])=>{const c=t.channels?.[key]||{};return <article key={key} style={{border:'1px solid #303a57',borderRadius:6,padding:8,fontSize:11}}><b>{name}</b><div style={{color:c.fresh?'#83dfce':'#9da9c7'}}>{c.status||'UNAVAILABLE'}</div><small>Idade {ms(c.age_ms)} · duração {ms(c.duration_ms)}</small><br/><small>Recebidos {c.accepted||0} · rejeitados {c.rejected||0} · expulsos {c.evicted||0}</small></article>})}
 </div><p style={{marginTop:10}}>{t.candidates?.length?t.candidates.map(c=>temporalNames[c.audio_source]+': '+c.status+' · distância '+ms(c.gap_ms)).join(' | '):'Nenhuma janela audiovisual recente compatível.'} Candidatos temporais não comprovam causa nem origem comum.</p></section>;
}
const timelineLabels={task:'Tarefa',reasoning:'Raciocínio / inferência',memory_expression:'Expressão de memória',procedural_expression:'Expressão procedural',model_expression:'Expressão do modelo',audio_lifecycle:'Estado do microfone',interface:'Cena de interface'};
const timelineColors=['#d0d8ff','#a58cff','#6ed8d3','#6eaaff','#e7a0d5','#f2ce91','#90b9f0'];
function EventTimeline({snapshot}){
 const events=Array.isArray(snapshot?.timeline?.events)?snapshot.timeline.events.filter(e=>Object.hasOwn(timelineLabels,e?.group)&&Number.isFinite(e.age_ms)&&e.age_ms>=0&&e.age_ms<=30000).slice(-256):[];
 return <section className="bn-wave-timeline"><header><div><h3>Sincronização · últimos 30 s</h3><small>Eventos recebidos pelo relógio monotônico — não aquisição sensorial.</small></div><span>{events.length} eventos</span></header>
 <svg viewBox="0 0 800 180" role="img" aria-label="Linha temporal de eventos cognitivos" preserveAspectRatio="xMidYMid meet">
 {Object.entries(timelineLabels).map(([key,label],i)=><g key={key}><text x="8" y={17+i*22} fill="#acb9df" fontSize="10">{label}</text><line x1="153" x2="790" y1={14+i*22} y2={14+i*22} stroke="#35405c"/>{events.filter(e=>e.group===key).map(e=><circle key={e.sequence} cx={790-e.age_ms/30000*637} cy={14+i*22} r="3" fill={timelineColors[i]}><title>{e.kind} · {Math.round(e.age_ms)} ms atrás{Number.isFinite(e.duration_ms)?' · duração '+Math.round(e.duration_ms)+' ms':''}</title></circle>)}</g>)}
 {[30,20,10,0].map(t=><text key={t} x={790-t/30*637} y="178" fill="#aab5d4" fontSize="10" textAnchor={t===0?'end':'start'}>{t===0?'agora':('-'+t+' s')}</text>)}</svg>
 {!events.length&&<small>Nenhum evento observado na janela. Isto não significa ausência de processamento.</small>}
 </section>;
}
const fhrrLabels={generation:'Geração',binding:'Associação',unbinding:'Recuperação',bundling:'Superposição',phase:'Fase'};
const fhrrGroups={encoding:'Codificação',association:'Associação',composition:'Composição',phase:'Transformação'};
const fhrrColors={generation:'#79b9ff',binding:'#9b8bff',unbinding:'#58d9d7',bundling:'#c3caff',phase:'#ee9ada'};
function valid(c){
 return c && fhrrLabels[c.id] && fhrrGroups[c.group] && Array.isArray(c.real) && Array.isArray(c.imag) && c.real.length>0 && c.real.length<=128 && c.real.length===c.imag.length && c.real.every(Number.isFinite) && c.imag.every(Number.isFinite);
}
function demoChannels(t){
 return Object.keys(fhrrLabels).map((id,j)=>({id,group:Object.keys(fhrrGroups)[j===0?0:j<=2?1:j===3?2:3],real:Array.from({length:96},(_,i)=>Math.cos(i*.095*(j+1)+t*(.8+j*.2)+j)),imag:Array.from({length:96},(_,i)=>Math.sin(i*.095*(j+1)+t*(.8+j*.2)+j)),dimensions:96,age_ms:0,sequence:0}));
}
export default function WaveViewer({kernel,lite=false}){
 const [mode,setMode]=useState('observed'),[scope,setScope]=useState('all'),[group,setGroup]=useState('vision'),[selected,setSelected]=useState('visual_roi'),[projection,setProjection]=useState('3d'),[part,setPart]=useState('real'),[paused,setPaused]=useState(false),[snapshot,setSnapshot]=useState(null),[error,setError]=useState('');
 const [domain,setDomain]=useState('activity'),[surfaceOpacity,setSurfaceOpacity]=useState(1),[wireOpacity,setWireOpacity]=useState(0),[palette,setPalette]=useState({}),[inspect,setInspect]=useState(null),[showPeaks,setShowPeaks]=useState(true),[pickedPeak,setPickedPeak]=useState(null);
 const style='surface';
 const [quality,setQuality]=useState('normal'),[autoOrbit,setAutoOrbit]=useState(false),[speed,setSpeed]=useState(1),[smoothing,setSmoothing]=useState(4),[gain,setGain]=useState(1.8);
 const canvas=useRef(null), source=useRef([]), config=useRef({}), [size,setSize]=useState([900,480]);
 const useActivity=mode==='observed'&&domain==='activity';
 const labels=useActivity?Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[1]])):fhrrLabels;
 const groups=useActivity?{vision:'Visão',audio:'Audição',memory:'Memória',motor:'Motor',reasoning:'Raciocínio',interface:'Interface'}:fhrrGroups;
 const colors={...(useActivity?Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[2]])):fhrrColors),...palette};
 const activity=useMemo(()=>buildActivity(snapshot,catalog),[snapshot]);
 const actual=useActivity?activity:(Array.isArray(snapshot?.channels)?snapshot.channels.filter(valid):[]);
 source.current=actual;
 config.current={mode,scope,group,selected,projection,part,paused,lite,labels,colors,useActivity};
 useEffect(()=>{
  if(mode!=='observed'||paused)return;
  if(kernel.bridge!=='pywebview'){setSnapshot(null);setError('Ponte real indisponível. Demonstração é opcional.');return;}
  let closed=false,timer;
  async function read(){
   try{const s=await kernel.call('get_wave_snapshot');if(closed)return;
    if(s?.ok&&s.schema==='waves.v1'&&Array.isArray(s.channels)){setSnapshot(s);setError('');}
    else {setSnapshot(null);setError(s?.error||'Telemetria de ondas indisponível no Kernel atual.');}
   }catch{if(!closed){setSnapshot(null);setError('Falha ao consultar o Kernel.');}}
   finally{if(!closed)timer=setTimeout(read,lite?1000:350);}
  }
  read();return()=>{closed=true;clearTimeout(timer);};
 },[mode,paused,kernel.bridge,kernel.call,lite]);
 useEffect(()=>{
  const el=canvas.current;if(!el)return;
  const ro=new ResizeObserver(()=>setSize([Math.max(1,el.clientWidth),Math.max(1,el.clientHeight)]));ro.observe(el);return()=>ro.disconnect();
 },[projection]);
 useEffect(()=>{
  const el=canvas.current;if(!el)return;const ctx=el.getContext('2d');if(!ctx)return;
  const [w,h]=size,dpr=Math.min(window.devicePixelRatio||1,2);el.width=Math.round(w*dpr);el.height=Math.round(h*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);
  let raf,last=0,elapsed=0,previous=0;const current=new Map();
  function draw(ts){
   raf=requestAnimationFrame(draw);const c=config.current;
   if(ts-last<(c.lite?66:33))return;const dt=previous?Math.min(.1,(ts-previous)/1000):0;previous=ts;last=ts;if(!c.paused&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches)elapsed+=dt;
   let list=c.mode==='demo'?demoChannels(elapsed):source.current;
   if(c.scope==='group')list=list.filter(v=>v.group===c.group);
   if(c.scope==='single')list=list.filter(v=>v.id===c.selected);
   ctx.clearRect(0,0,w,h);
   const bg=ctx.createLinearGradient(0,0,w,h);bg.addColorStop(0,'#070a14');bg.addColorStop(1,'#10152e');ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
   ctx.strokeStyle='#a1b7f514';ctx.lineWidth=1;
   for(let i=0;i<=10;i++){const x=24+(w-48)*i/10;ctx.beginPath();ctx.moveTo(x,18);ctx.lineTo(x,h-30);ctx.stroke();}
   for(let i=0;i<=8;i++){const y=18+(h-48)*i/8;ctx.beginPath();ctx.moveTo(24,y);ctx.lineTo(w-24,y);ctx.stroke();}
   if(!list.length){ctx.fillStyle='#afbbd6';ctx.font='13px sans-serif';ctx.textAlign='center';ctx.fillText('Nenhuma amostra para esta seleção',w/2,h/2);return;}
   const overlay=c.scope==='overlay', band=(h-60)/(overlay?1:list.length);
   list.forEach((v,j)=>{
    const key=c.mode+':'+v.id+':'+c.part, target=v.real.map((r,i)=>c.useActivity?r:c.part==='imag'?v.imag[i]:c.part==='amplitude'?Math.hypot(r,v.imag[i]):c.part==='phase'?Math.atan2(v.imag[i],r):r);
    let values=current.get(key);if(!values||values.length!==target.length){values=target.slice();current.set(key,values);}
    if(!c.paused)for(let i=0;i<values.length;i++)values[i]+=(target[i]-values[i])*(c.mode==='demo'||window.matchMedia('(prefers-reduced-motion: reduce)').matches?1:Math.min(1,dt*10));
    const color=c.colors[v.id], mid=30+band*(overlay?.5:j+.5), amp=Math.min(band*.32,h*.18), layers=1;
    const scale=c.useActivity?Math.max(1,...source.current.flatMap(v=>v.real)):Math.max(1,...values.map(Math.abs));
    for(let layer=layers-1;layer>=0;layer--){
     const depth=0;
     ctx.beginPath();ctx.strokeStyle=color;ctx.globalAlpha=layer===0?1:.10+(1-depth)*.22;ctx.lineWidth=layer===0?1.8:.85;
     const points=values.map((a,i)=>[26+i/(values.length-1||1)*(w-64-depth*36)+depth*24,mid-depth*Math.min(20,band*.24)-a/scale*amp*(1-depth*.20)]);
     ctx.moveTo(...points[0]);for(let i=1;i<points.length-1;i++){const a=points[i],b=points[i+1];ctx.quadraticCurveTo(a[0],a[1],(a[0]+b[0])/2,(a[1]+b[1])/2);}if(points.length>1)ctx.lineTo(...points[points.length-1]);ctx.stroke();
    }
    ctx.globalAlpha=1;ctx.fillStyle=color;ctx.font='11px monospace';ctx.textAlign='left';ctx.fillText(c.labels[v.id],28,overlay?28+j*15:Math.max(14,mid-band*.38));
   });
   ctx.fillStyle='#8f9cbb';ctx.font='11px monospace';ctx.textAlign='right';ctx.fillText(c.mode==='demo'?'posição simulada':c.useActivity?'tempo · últimos 30 s':'índice de dimensão amostrada',w-24,h-10);
  }
  raf=requestAnimationFrame(draw);return()=>cancelAnimationFrame(raf);
 },[size,projection]);
 const visible=(scope==='all'||scope==='overlay')?actual:scope==='group'?actual.filter(c=>c.group===group):actual.filter(c=>c.id===selected);
 return <section className="bn-waves">
  <header><div><small>COGNIÇÃO / WAVES</small><h2>Campo de ondas</h2><p>Atividade observada por sistema e fasores hiperdimensionais</p></div><span className="bn-wave-status">{mode==='demo'?'SIMULADO':paused?'PAUSADO':error?'INDISPONÍVEL':useActivity?(activity.length?'OBSERVED':snapshot?'EMPTY':'AGUARDANDO'):snapshot?.status||'AGUARDANDO'}</span></header>
  <div className="bn-wave-stage">
   {projection==='3d'?<WaveField3D channels={actual} {...{mode,scope,group,selected,part,paused,lite,style,quality,autoOrbit,speed,smoothing,gain,demoChannels,colors,surfaceOpacity,wireOpacity,domain,showPeaks}} onPeak={m=>setPickedPeak(m)} onFallback={()=>setProjection('2d')}/>:<canvas ref={canvas} aria-label="Traços das componentes complexas"/>}
   {projection==='3d'&&mode==='observed'&&!visible.length&&<div className="bn-wave-empty bn-wave-no-data">Nenhuma amostra real nesta seleção. Consulte o estado dos produtores abaixo.</div>}
   <div className="bn-wave-hud"><span>{projection==='3d'?'WEBGL · CAMPO 3D':'2D · AMOSTRAS'}</span><span>{mode==='demo'?(projection==='3d'&&(scope==='all'||scope==='overlay')?'DEMONSTRAÇÃO · RELEVO CONECTADO':'DEMONSTRAÇÃO'):visible.length+' canais observados'}</span></div>
   {useActivity&&pickedPeak&&<div className="bn-wave-peak-info"><button aria-label="Fechar pico" onClick={()=>setPickedPeak(null)}>×</button><b style={{color:pickedPeak.color}}>{pickedPeak.label}</b><span>{pickedPeak.peak.value} evento(s) no intervalo selecionado</span><small>{pickedPeak.peak.age_start_ms/1000}–{pickedPeak.peak.age_end_ms/1000} s antes da seleção</small><small>{Object.entries(pickedPeak.peak.states).map(([k,v])=>k+' ×'+v).join(' · ')}</small><small>Contagem de registros, não amplitude sensorial.</small><button onClick={()=>{setScope('single');setSelected(pickedPeak.id);setInspect(pickedPeak.id);}}>Isolar esta onda</button></div>}
   <details className="bn-wave-drawer"><summary>⚙ Configurações</summary><div className="bn-wave-controls">
   <label>Fonte<select value={mode} onChange={e=>{setPaused(false);setMode(e.target.value);setScope('all');setGroup(e.target.value==='demo'||domain==='fhrr'?'association':'vision');setSelected(e.target.value==='demo'||domain==='fhrr'?'binding':'visual_roi');setInspect(null);setPickedPeak(null);}}><option value="observed">Kernel · amostras reais</option><option value="demo">Demonstração matemática</option></select></label>
   {mode==='observed'&&<label>Domínio<select value={domain} onChange={e=>{setDomain(e.target.value);setScope('all');setGroup(e.target.value==='activity'?'vision':'association');setSelected(e.target.value==='activity'?'visual_roi':'binding');setInspect(null);setPickedPeak(null);}}><option value="activity">Atividade por sistema · tempo</option><option value="fhrr">Fasores FHRR · dimensão</option></select></label>}
   <label>Escopo<select value={scope} onChange={e=>setScope(e.target.value)}><option value="all">{mode==='demo'&&projection==='3d'?'Todas · relevo conectado':'Todas · camadas'}</option>{!(mode==='demo'&&projection==='3d')&&<option value="overlay">Todas · sobrepostas</option>}<option value="group">Grupo delimitado</option><option value="single">Isolada</option></select></label>
   {scope==='group'&&<label>Grupo<select value={group} onChange={e=>setGroup(e.target.value)}>{Object.entries(groups).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   {scope==='single'&&<label>Canal<select value={selected} onChange={e=>setSelected(e.target.value)}>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   <label>Vista<select value={projection} onChange={e=>{setProjection(e.target.value);if(mode==='demo'&&e.target.value==='3d'&&scope==='overlay')setScope('all');}}><option value="3d">3D · campo WebGL</option><option value="2d">2D · traços</option></select></label>
   {!useActivity&&<label>Componente<select value={part} onChange={e=>setPart(e.target.value)}><option value="real">Real</option><option value="imag">Imaginária</option><option value="amplitude">Amplitude</option><option value="phase">Fase</option></select></label>}
   {projection==='3d'&&<>
    <label>Opacidade da superfície · {Math.round(surfaceOpacity*100)}%<input type="range" min=".05" max="1" step=".01" value={surfaceOpacity} onChange={e=>setSurfaceOpacity(Number(e.target.value))}/></label>
    <label>Textura de linhas · {Math.round(wireOpacity*100)}%<input type="range" min="0" max="1" step=".01" value={wireOpacity} onChange={e=>setWireOpacity(Number(e.target.value))}/></label>
    <details><summary>Cores dos canais</summary>{Object.entries(labels).map(([id,name])=><label key={id}>{name}<input type="color" value={colors[id]} onChange={e=>setPalette(v=>({...v,[id]:e.target.value}))}/></label>)}<button onClick={()=>setPalette({})}>Restaurar cores</button></details>
    {useActivity&&<label className="bn-wave-check"><input type="checkbox" checked={showPeaks} onChange={e=>setShowPeaks(e.target.checked)}/> Marcadores dos picos</label>}
    <label>Qualidade<select value={quality} onChange={e=>setQuality(e.target.value)}><option value="low">Leve</option><option value="normal">Normal</option><option value="high">Alta</option></select></label>
    {!useActivity&&<label>Suavidade · {smoothing}<input type="range" min="0" max="8" value={smoothing} onChange={e=>setSmoothing(Number(e.target.value))}/></label>}
    <label>Intensidade visual · {gain.toFixed(1)}<input type="range" min=".5" max="3" step=".1" value={gain} onChange={e=>setGain(Number(e.target.value))}/></label>
    <label>Velocidade · {speed.toFixed(1)}×<input type="range" min=".2" max="2" step=".1" value={speed} onChange={e=>setSpeed(Number(e.target.value))}/></label>
    <label className="bn-wave-check"><input type="checkbox" checked={autoOrbit} onChange={e=>setAutoOrbit(e.target.checked)}/> Rotação automática</label>
   </>}
   <button type="button" onClick={()=>setPaused(v=>!v)}>{paused?'Retomar':'Pausar'}</button>
   </div></details>
  </div>
  {mode==='demo'&&projection==='3d'&&(scope==='all'||scope==='overlay')&&<div className="bn-wave-legend" aria-label="Escala topográfica de altura"><span>Baixo</span><span style={{width:150,height:10,alignSelf:'center',borderRadius:4,background:'linear-gradient(90deg,#144094,#24bd8c,#efc542,#eb4d2e)'}}/><span>Alto · altura simulada</span></div>}
  <div className="bn-wave-legend">{(mode==='demo'?Object.keys(fhrrLabels).map(id=>({id})):visible).map(c=><button key={c.id} title={'Isolar '+labels[c.id]} onClick={()=>{setScope('single');setSelected(c.id);setInspect(c.id);}}><i style={{background:mode==='demo'&&projection==='3d'&&(scope==='all'||scope==='overlay')?'#aebbd2':colors[c.id]}}/>{labels[c.id]}</button>)}{scope!=='all'&&<button onClick={()=>{setScope('all');setInspect(null);}}>Ver todas</button>}</div>
  <div className="bn-wave-meta"><strong>{mode==='demo'?'DEMONSTRAÇÃO — não representa atividade do Kernel':error||(useActivity?'Registros reais retidos por intervalo de 500 ms; não são ondas físicas.':'Amostras FHRR reais por operação; não são frequências temporais.')}</strong><span>{mode==='demo'&&projection==='3d'&&(scope==='all'||scope==='overlay')?'Relevo sintético: X = amostra; Z = interpolação entre canais; Y = componente. Cor = altura, não identidade.':useActivity?'X = tempo (−30 s até agora); Y = contagem de eventos por 500 ms, escala comum; Z = camada/largura visual. Contagens dos registros retidos; zero não prova ausência de atividade. Marcadores: maior pico por canal, até 12 no modo isolado.':'X = dimensão; Y = componente; Z = varredura de fase/posição visual. Suavização e câmera não são atividade medida.'}</span></div>
  {useActivity&&<details className="bn-wave-analysis" open={undefined}><summary>Identificação de picos · {visible.length} canais</summary><div className="bn-wave-channels">{visible.map(c=><article key={c.id}><i style={{background:colors[c.id]}}/><b>{c.label}</b><span>{c.source==='temporal_receipts'?'Recibos do produtor':'Eventos da ponte'} · contagem de eventos, não intensidade sensorial</span>{c.peaks.map(p=><small key={p.index}><button className="bn-wave-peak-link" onClick={()=>setPickedPeak({id:c.id,label:c.label,color:colors[c.id],peak:p})}>{p.value} evento(s)</button> · {p.age_start_ms/1000}–{p.age_end_ms/1000} s atrás · {Object.entries(p.states).map(([k,v])=>k+' ×'+v).join(', ')}</small>)}</article>)}</div></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Sinais medidos · visão e áudio</summary><MeasuredSignals snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Presente perceptivo · sincronização</summary><TemporalPresent snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Telemetria temporal · últimos 30 s</summary><EventTimeline snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Detalhes dos canais · {visible.length}</summary><div className="bn-wave-channels">{visible.map(c=><article key={c.id}><i style={{background:colors[c.id]}}/><b>{labels[c.id]}</b><span>{useActivity?'60 intervalos de 500 ms · histórico limitado':c.dimensions+' dimensões · '+c.real.length+' amostras'}</span><small>{Math.round(c.age_ms)} ms na última leitura · seq {c.sequence}{c.age_ms>3000?' · histórico':''}</small></article>)}</div></details>}
 </section>;
}
