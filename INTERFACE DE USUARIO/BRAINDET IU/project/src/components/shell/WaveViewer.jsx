import React, {useEffect, useMemo, useRef, useState} from 'react';
import './waveViewer.css';
import WaveField3D from './WaveField3D.jsx';
import ActiveWaveDetails from './ActiveWaveDetails.jsx';
import {activeLabels,activeGroups,activeColors,buildActiveChannels} from './activeWaveModel.mjs';
import {catalog,buildActivity,buildSignals,signalSpecs} from './kernelWaveModel.mjs';
import {DEFAULTS,valuesFor,axisFor,ticksFor,stepSegments} from './waveAnalytical.mjs';
const temporalNames={spatial:'Espaço / cursor',windows:'Janelas',uia:'UIA',visual_peripheral:'Gênese · visão contínua',visual_roi:'Visão ROI',microphone:'Microfone',audio_output:'Saída de áudio',motor:'Motor',moac:'Memória MOAC',situation:'Memória situacional',hmem_recall:'HMEM · recuperação',hmem_record:'HMEM · registro',pdag_recall:'P-DAG · recuperação',pdag_update:'P-DAG · atualização'};
function MeasuredSignals({snapshot}){
 const signals=buildSignals(snapshot);
 return <section className="bn-wave-timeline"><h3>Sinais medidos · últimos 30 s</h3><small>Pontos reais por amostra; lacunas não são preenchidas com zeros. Escalas independentes.</small>
 {signals.map(s=><article key={s.key} style={{marginTop:10}}><b style={{fontSize:12}}>{s.label}</b>{s.points.length?<svg viewBox="0 0 600 76" role="img" aria-label={s.label}><line x1="30" y1="56" x2="580" y2="56" stroke="#53617b"/><line x1="30" y1="8" x2="30" y2="56" stroke="#53617b"/><text x="2" y="12" fill="#aab5d4" fontSize="10">{s.unit==='%'?'100%':s.max}</text><text x="8" y="56" fill="#aab5d4" fontSize="10">0</text>{s.points.map((p,i)=><circle key={p.sequence??i} cx={580-p.age_ms/30000*550} cy={56-p.value/s.max*48} r="3.5" fill={s.source.startsWith('visual_')?'#44d7aa':'#e98cdb'}><title>{p.status} · {s.unit==='%'?(p.value*100).toFixed(1)+'%':p.value.toFixed(3)+' '+s.unit} · {Math.round(p.age_ms)} ms atrás</title></circle>)}<text x="30" y="72" fill="#aab5d4" fontSize="10">−30 s</text><text x="550" y="72" fill="#aab5d4" fontSize="10">agora</text></svg>:<p style={{fontSize:11}}>Sem amostra de métrica autorizada nesta janela.</p>}</article>)}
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
function describeWaveAxes({mode,projection,scope,useSignals,useActivity,realRelief,fhrrRelief,smoothTime}) {
 if (mode === 'demo' && projection === '3d' && ['all','overlay','terrain'].includes(scope)) {
  return 'Relevo sintético: X = amostra; Z = interpolação entre canais; Y = componente. Cor = altura, não identidade.';
 }
 if (useSignals) return 'X = tempo (s); Y = unidade da medida; pontos sem interpolação.';
 if (realRelief) {
  const profile = smoothTime ? 'interpolado entre centros dos intervalos; não cria novos registros.' : 'bruto em degraus.';
  return 'Relevo de contagens retidas: X = tempo; Y = eventos por 500 ms (altura relativa à escala comum); Z = canais observados e interpolação visual entre eles. Cor = altura, não identidade. Zero não prova inatividade. Perfil ' + profile;
 }
 if (useActivity) return 'X = tempo (−30 s até agora); Y = contagem de eventos por 500 ms; Z = camada/largura visual no 3D. Contagens dos registros retidos; zero não prova ausência de atividade. Marcadores: maior pico por canal, até 12 no modo isolado. Antes do primeiro registro, o gráfico 2D deixa lacuna.';
 if (fhrrRelief) return 'X = dimensão amostrada; Y = componente FHRR; Z = interpolação gráfica entre operações reais. Amostras históricas não implicam atividade atual.';
 return 'X = dimensão; Y = componente; Z = varredura de fase/posição visual. Suavização e câmera não são atividade medida.';
}
export default function WaveViewer({kernel,lite=false}){
 const [mode,setMode]=useState('observed'),[scope,setScope]=useState('terrain'),[group,setGroup]=useState('total'),[selected,setSelected]=useState('active_total'),[projection,setProjection]=useState(DEFAULTS.projection),[part,setPart]=useState(DEFAULTS.part),[paused,setPaused]=useState(false),[snapshot,setSnapshot]=useState(null),[error,setError]=useState('');
 const [domain,setDomain]=useState('active'),[surfaceOpacity,setSurfaceOpacity]=useState(DEFAULTS.surfaceOpacity),[wireOpacity,setWireOpacity]=useState(DEFAULTS.wireOpacity),[palette,setPalette]=useState({}),[inspect,setInspect]=useState(null),[showPeaks,setShowPeaks]=useState(true),[pickedPeak,setPickedPeak]=useState(null);
 const [scaleMode,setScaleMode]=useState('common'),[fixedMax,setFixedMax]=useState(5),[smoothTime,setSmoothTime]=useState(true);
 const style='surface';
 const [quality,setQuality]=useState(DEFAULTS.quality),[autoOrbit,setAutoOrbit]=useState(DEFAULTS.autoOrbit),[speed,setSpeed]=useState(DEFAULTS.speed),[smoothing,setSmoothing]=useState(DEFAULTS.smoothing),[gain,setGain]=useState(DEFAULTS.gain);
 const canvas=useRef(null), source=useRef([]), config=useRef({}), [size,setSize]=useState([900,480]);
 const useActive=mode==='observed'&&domain==='active';
 const [genesis,setGenesis]=useState(null);
 const visual=snapshot?.temporal?.channels?.visual_peripheral;
 const visualField=snapshot?.active?.channels?.find(c=>c.operation==='visual_peripheral');
 const activeChannels=useMemo(()=>buildActiveChannels(snapshot),[snapshot]);
 const useActivity=mode==='observed'&&domain==='activity';
 const useSignals=mode==='observed'&&domain==='signals';
 const measured=useMemo(()=>buildSignals(snapshot).map(s=>({...s,id:s.key,group:s.source.startsWith('visual_')?'vision':'audio',real:[],imag:[],age_ms:s.points.length?Math.min(...s.points.map(p=>p.age_ms)):null,sequence:s.points.at(-1)?.sequence??0})),[snapshot]);
 const signalLabels=Object.fromEntries(signalSpecs.map(s=>[s.key,s.label]));
 const labels=useActive?activeLabels:useSignals?signalLabels:useActivity?Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[1]])):fhrrLabels;
 const groups=useActive?activeGroups:useSignals?{vision:'Visão',audio:'Audição'}:useActivity?{vision:'Visão',audio:'Audição',memory:'Memória',motor:'Motor',reasoning:'Raciocínio',interface:'Interface'}:fhrrGroups;
 const colors={...(useActive?activeColors:useSignals?{changed_fraction:'#44d7aa',mean_delta:'#70bce8',rms:'#e98cdb',peak:'#b88aff'}:useActivity?Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[2]])):fhrrColors),...palette};
 const activity=useMemo(()=>buildActivity(snapshot,catalog),[snapshot]);
 const actual=useActive?activeChannels:useSignals?measured.filter(s=>s.points.length):useActivity?activity:(Array.isArray(snapshot?.channels)?snapshot.channels.filter(valid):[]);
 source.current=actual;
 config.current={mode,scope,group,selected,projection,part,paused,lite,labels,colors,useActivity,useSignals,scaleMode,fixedMax,speed};
 useEffect(()=>{
  if(mode!=='observed'||paused)return;
  if(kernel.bridge!=='pywebview'){setSnapshot(null);setError('Ponte real indisponível. Demonstração é opcional.');return;}
  let closed=false,timer;
  async function read(){
   try{const s=await kernel.call('get_wave_snapshot');if(closed)return;
    if(s?.ok&&s.schema==='waves.v1'&&Array.isArray(s.channels)){setSnapshot(s);setError('');
     if(!s.temporal?.history?.visual_peripheral?.length){
       const state=await kernel.call('get_genesis_status').catch(()=>null);
       if(!closed)setGenesis(state?.status||'UNAVAILABLE');
     }else setGenesis(null);}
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
  let raf,last=0,elapsed=0,previous=0;
  function draw(ts){
   raf=requestAnimationFrame(draw);const c=config.current;
   if(ts-last<(c.lite?66:33))return;
   const dt=previous?Math.min(.1,(ts-previous)/1000):0;previous=ts;last=ts;
   if(!c.paused&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches)elapsed+=dt*c.speed;
   const kind=c.mode==='demo'?'demo':c.useActivity?'activity':c.useSignals?'signals':'fhrr';
   let list=c.mode==='demo'?demoChannels(elapsed):source.current;
   if(c.scope==='group')list=list.filter(v=>v.group===c.group);
   if(c.scope==='single')list=list.filter(v=>v.id===c.selected);
   ctx.clearRect(0,0,w,h);
   const bg=ctx.createLinearGradient(0,0,w,h);bg.addColorStop(0,'#070a14');bg.addColorStop(1,'#10152e');ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
   ctx.font='11px monospace';ctx.fillStyle='#aebbd6';ctx.textAlign='left';
   if(!list.length){ctx.textAlign='center';ctx.fillText('Nenhuma amostra real nesta seleção',w/2,h/2);return;}
   const data=list.map(v=>({v,values:valuesFor(v,kind,c.part)}));
   const overlay=c.scope==='overlay'&&kind!=='signals'&&c.scaleMode!=='channel';
   const left=78,right=Math.max(left+1,w-26),top=62,bottom=h-46,band=Math.max(1,(bottom-top)/(overlay?1:data.length));
   const common=data.flatMap(d=>d.values),fixed=c.scaleMode==='fixed';
   const format=(value)=>kind==='activity'?String(value):Math.abs(value)<.00001?'0':Number(value.toFixed(2)).toString();
   data.forEach(({v,values},j)=>{
    const axis=axisFor(kind,c.part,c.scaleMode==='channel'?values:common,{fixed,fixedMax:c.fixedMax,signal:v});
    const y0=top+(overlay?0:j*band)+17,y1=Math.max(y0+1,top+(overlay?1:j+1)*band-12);
    const y=value=>y1-(value-axis.min)/(axis.max-axis.min)*(y1-y0);
    const x=u=>left+u*(right-left);
    ctx.font='11px monospace';ctx.textAlign='left';ctx.fillStyle=c.colors[v.id]||'#d8e2f6';
    if(!overlay||j===0)ctx.fillText((overlay?'Canais sobrepostos':c.labels[v.id])+' · '+axis.unit,left,y0-5);
    if(!overlay||j===0){
     const ticks=band<85?[axis.min,axis.max]:ticksFor(axis,kind);
     ctx.lineWidth=1;ctx.textAlign='right';
     for(const t of ticks){const yy=y(t);ctx.strokeStyle='#a1b7f522';ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(right,yy);ctx.stroke();ctx.fillStyle='#b3c0dc';ctx.fillText(format(t)+(axis.unit==='%'?'%':''),left-8,yy+4);}
     for(let k=0;k<=6;k++){ctx.strokeStyle='#a1b7f514';ctx.beginPath();ctx.moveTo(x(k/6),y0);ctx.lineTo(x(k/6),y1);ctx.stroke();}
    }
    ctx.save();ctx.beginPath();ctx.rect(left,y0,right-left,y1-y0);ctx.clip();ctx.strokeStyle=c.colors[v.id]||'#d8e2f6';ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=1.8;ctx.beginPath();
    if(kind==='activity'){
     let prior=null;
     for(const s of stepSegments(values)){const a=x(s.from),b=x(s.to),yy=y(s.value);if(prior&&prior.to===s.from){ctx.lineTo(a,yy);}else ctx.moveTo(a,yy);ctx.lineTo(b,yy);prior=s;}
     ctx.stroke();
    }else if(kind==='signals'){
     v.points.forEach((point,i)=>{ctx.beginPath();ctx.arc(x(1-point.age_ms/30000),y(values[i]),3.5,0,2*Math.PI);ctx.fill();});
    }else{
     const indices=kind==='fhrr'&&Array.isArray(v.indices)&&v.indices.length===values.length?v.indices:null;
     const dim=Math.max(1,...list.map(ch=>ch.dimensions||1))-1||1;
     values.forEach((value,i)=>{const xx=x((indices?indices[i]:kind==='fhrr'&&values.length>1?i*Math.max(0,v.dimensions-1)/(values.length-1):i)/dim),yy=y(value);if(i===0)ctx.moveTo(xx,yy);else ctx.lineTo(xx,yy);});ctx.stroke();
    }
    ctx.restore();
    if(values.some(v=>Number.isFinite(v)&&(v>axis.max||v<axis.min))){ctx.fillStyle='#f3be82';ctx.textAlign='right';ctx.fillText('Fora da escala fixa',right,y0+12);}
   });
   ctx.fillStyle='#b3c0dc';ctx.textAlign='center';ctx.font='11px monospace';
   const time=kind==='activity'||kind==='signals';
   for(let k=0;k<=6;k++){const frac=k/6,dim=Math.max(1,...list.map(v=>v.dimensions||1))-1;const label=time?(k===6?'agora':(k*5-30)+' s'):String(Math.round(frac*dim));ctx.textAlign=k===0?'left':k===6?'right':'center';ctx.fillText(label,left+frac*(right-left),bottom+6);}
   ctx.textAlign='center';ctx.fillText(time?'Tempo relativo à última leitura (s)':kind==='demo'?'Índice da amostra simulada':'Índice da dimensão amostrada', (left+right)/2,h-12);
  }
  raf=requestAnimationFrame(draw);return()=>cancelAnimationFrame(raf);
 },[size,projection]);
 const visible=(scope==='all'||scope==='overlay'||scope==='terrain')?actual:scope==='group'?actual.filter(c=>c.group===group):actual.filter(c=>c.id===selected);
 const realRelief=useActivity&&projection==='3d'&&scope==='terrain';
 const fhrrRelief=mode==='observed'&&projection==='3d'&&(domain==='fhrr'&&scope==='terrain'||useActive&&scope!=='overlay');
 const fhrrCount=Array.isArray(snapshot?.channels)?snapshot.channels.filter(valid).length:0;
 const legendChannels=mode==='demo'?Object.keys(fhrrLabels).map(id=>({id})):(realRelief||fhrrRelief)?[...visible].sort((a,b)=>a.group.localeCompare(b.group)||a.id.localeCompare(b.id)):visible;
 const axisDescription=useActive?'X = dimensão amostrada; Y = contribuição FHRR amortecida (adimensional; fase em rad no 2D); Z = interpolação espacial entre operações e campo composto. O composto é uma soma, não uma fonte adicional. Cor e suavização são representação gráfica.':describeWaveAxes({mode,projection,scope,useSignals,useActivity,realRelief,fhrrRelief,smoothTime});
 const activeStatus=actual.length?'EXPERIMENTAL':snapshot?'EMPTY':'AGUARDANDO';
 return <section className="bn-waves">
  <header><div><small>COGNIÇÃO / WAVES</small><h2>Campo de ondas</h2><p>Atividade observada por sistema e fasores hiperdimensionais</p></div><span className="bn-wave-status">{mode==='demo'?'SIMULADO':paused?'PAUSADO':error?'INDISPONÍVEL':useActive?activeStatus:(useActivity||useSignals)?(actual.length?'OBSERVED':snapshot?'EMPTY':'AGUARDANDO'):snapshot?.status||'AGUARDANDO'}</span></header>
  <div className="bn-wave-stage" style={projection==='2d'&&!(scope==='overlay'&&!useSignals&&scaleMode!=='channel')?{minHeight:Math.max(360,110+(mode==='demo'?(scope==='single'?1:scope==='group'?2:5):visible.length)*95)}:undefined}>
   {projection==='3d'?<WaveField3D channels={actual} {...{mode,scope,group,selected,part,paused,lite,style,quality,autoOrbit,speed,smoothing,gain,demoChannels,colors,surfaceOpacity,wireOpacity,domain,showPeaks,smoothTime}} onPeak={m=>setPickedPeak(m)} onFallback={()=>{setProjection('2d');if(scope==='terrain')setScope('all');}}/>:<canvas ref={canvas} aria-label="Gráfico analítico com eixos e unidades de medida"/>}
   {projection==='3d'&&mode==='observed'&&!visible.length&&<div className="bn-wave-empty bn-wave-no-data">{useActive?'Sem representações ativas nesta janela. Execute uma consulta ou tarefa; o campo expira após 12 s.':'Nenhuma amostra real nesta seleção. Consulte o estado dos produtores abaixo.'}</div>}
   <div className="bn-wave-hud"><span>{projection==='3d'?'WEBGL · CAMPO 3D':'2D · AMOSTRAS'}</span><span>{mode==='demo'?(projection==='3d'&&(scope==='all'||scope==='overlay'||scope==='terrain')?'DEMONSTRAÇÃO · RELEVO CONECTADO':'DEMONSTRAÇÃO'):visible.length+' canais observados'+(useActivity&&projection==='3d'&&scope==='terrain'?' · RELEVO DE REGISTROS'+(smoothTime?' · INTERPOLADO':' · BRUTO'):fhrrRelief?(useActive?' · CAMPO ATIVO':' · RELEVO FHRR ESPACIAL'):'')}</span></div>
   {useActivity&&pickedPeak&&<div className="bn-wave-peak-info"><button aria-label="Fechar pico" onClick={()=>setPickedPeak(null)}>×</button><b style={{color:pickedPeak.color}}>{pickedPeak.label}</b><span>{pickedPeak.peak.value} evento(s) no intervalo selecionado</span><small>{pickedPeak.peak.age_start_ms/1000}–{pickedPeak.peak.age_end_ms/1000} s antes da seleção</small><small>{Object.entries(pickedPeak.peak.states).map(([k,v])=>k+' ×'+v).join(' · ')}</small><small>Contagem de registros, não amplitude sensorial.</small><button onClick={()=>{setScope('single');setSelected(pickedPeak.id);setInspect(pickedPeak.id);}}>Isolar esta onda</button></div>}
   <details className="bn-wave-drawer"><summary>⚙ Configurações</summary><div className="bn-wave-controls">
   <label>Fonte<select value={mode} onChange={e=>{setPaused(false);setMode(e.target.value);setScope(e.target.value==='observed'&&domain!=='signals'&&projection==='3d'?'terrain':'all');if(e.target.value==='observed'&&domain==='signals')setProjection('2d');setGroup(e.target.value==='demo'||domain==='fhrr'?'association':domain==='active'?'total':'vision');setSelected(e.target.value==='demo'||domain==='fhrr'?'binding':domain==='active'?'active_total':domain==='signals'?'changed_fraction':'visual_roi');setInspect(null);setPickedPeak(null);}}><option value="observed">Kernel · amostras reais</option><option value="demo">Demonstração matemática</option></select></label>
   {mode==='observed'&&<label>Domínio<select value={domain} onChange={e=>{setDomain(e.target.value);setScope(e.target.value!=='signals'&&projection==='3d'?'terrain':'all');if(e.target.value==='signals')setProjection('2d');setGroup(e.target.value==='active'?'total':e.target.value==='fhrr'?'association':'vision');setSelected(e.target.value==='active'?'active_total':e.target.value==='activity'?'visual_roi':e.target.value==='signals'?'changed_fraction':'binding');setInspect(null);setPickedPeak(null);}}><option value="active">Campo ativo · hipervetores amortecidos</option><option value="activity">Atividade por sistema · tempo</option><option value="fhrr">Fasores FHRR · dimensão</option><option value="signals">Sinais medidos · visão e áudio</option></select></label>}
   <label>Escopo<select value={scope} onChange={e=>setScope(e.target.value)}>{mode==='observed'&&!useSignals&&projection==='3d'&&<option value="terrain">Todas · relevo conectado</option>}<option value="all">{mode==='demo'&&projection==='3d'?'Todas · relevo conectado':'Todas · camadas'}</option>{!(mode==='demo'&&projection==='3d')&&<option value="overlay" disabled={useSignals||useActive&&projection==='3d'||projection==='2d'&&scaleMode==='channel'}>Todas · sobrepostas</option>}<option value="group">Grupo delimitado</option><option value="single">Isolada</option></select></label>
   {scope==='group'&&<label>Grupo<select value={group} onChange={e=>setGroup(e.target.value)}>{Object.entries(groups).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   {scope==='single'&&<label>Canal<select value={selected} onChange={e=>setSelected(e.target.value)}>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   <label>Vista<select value={projection} onChange={e=>{setProjection(e.target.value);if(e.target.value==='2d'&&scope==='terrain')setScope('all');if(e.target.value==='3d'&&mode==='observed'&&!useSignals&&(scope==='all'||useActive&&scope==='overlay'))setScope('terrain');if(mode==='demo'&&e.target.value==='3d'&&scope==='overlay')setScope('all');}}><option value="3d" disabled={useSignals}>3D · campo WebGL</option><option value="2d">2D · traços</option></select></label>
   {!useActivity&&!useSignals&&<label>Componente<select value={part} onChange={e=>setPart(e.target.value)}><option value="real">Real</option><option value="imag">Imaginária</option><option value="amplitude">Amplitude</option><option value="phase">Fase</option></select></label>}
   {projection==='2d'&&!useSignals&&<><label>Escala<select value={scaleMode} onChange={e=>{setScaleMode(e.target.value);if(e.target.value==='channel'&&scope==='overlay')setScope('all');}}><option value="common">Automática · comum</option><option value="channel">Automática · por canal</option><option value="fixed">Fixa</option></select></label>{useActivity&&scaleMode==='fixed'&&<label>Máximo · eventos / 500 ms<input type="number" min="1" max="256" value={fixedMax} onChange={e=>setFixedMax(Math.max(1,Math.min(256,Number(e.target.value)||1)))}/></label>}</>}
   {projection==='3d'&&<>
    <label>Opacidade da superfície · {Math.round(surfaceOpacity*100)}%<input type="range" min=".05" max="1" step=".01" value={surfaceOpacity} onChange={e=>setSurfaceOpacity(Number(e.target.value))}/></label>
    <label>Textura de linhas · {Math.round(wireOpacity*100)}%<input type="range" min="0" max="1" step=".01" value={wireOpacity} onChange={e=>setWireOpacity(Number(e.target.value))}/></label>
    <details><summary>Cores dos canais</summary>{Object.entries(labels).map(([id,name])=><label key={id}>{name}<input type="color" value={colors[id]} onChange={e=>setPalette(v=>({...v,[id]:e.target.value}))}/></label>)}<button onClick={()=>setPalette({})}>Restaurar cores</button></details>
    {realRelief&&<label>Perfil temporal<select value={smoothTime?'smooth':'raw'} onChange={e=>setSmoothTime(e.target.value==='smooth')}><option value="smooth">Interpolado · sem exceder contagens</option><option value="raw">Bruto · degraus</option></select></label>}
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
  {fhrrRelief&&<div className="bn-wave-legend"><span>Baixo</span><span style={{width:150,height:10,alignSelf:'center',background:'linear-gradient(90deg,#144094,#24bd8c,#efc542,#eb4d2e)',borderRadius:4}}/><span>{useActive?'Alto · contribuição amortecida':'Alto · componente FHRR projetada'}</span><span>Ordem Z dos canais abaixo</span></div>}
  {useActivity&&projection==='3d'&&scope==='terrain'&&<div className="bn-wave-legend"><span>0</span><span style={{width:150,height:10,alignSelf:'center',background:'linear-gradient(90deg,#144094,#24bd8c,#efc542,#eb4d2e)',borderRadius:4}}/><span>{Math.max(1,...actual.flatMap(c=>c.real))} eventos / 500 ms · escala comum</span><span>Ordem Z dos canais abaixo</span></div>}
  <div className="bn-wave-legend">{legendChannels.map((c,i)=><button key={c.id} title={'Isolar '+labels[c.id]} onClick={()=>{setScope('single');setSelected(c.id);setInspect(c.id);}}><i style={{background:realRelief||fhrrRelief||mode==='demo'&&projection==='3d'&&(scope==='all'||scope==='overlay')?'#aebbd2':colors[c.id]}}/>{realRelief||fhrrRelief?(i+1)+' · ':''}{labels[c.id]}</button>)}{scope!=='all'&&scope!=='terrain'&&<button onClick={()=>{setScope(mode==='observed'&&!useSignals&&projection==='3d'?'terrain':'all');setInspect(null);}}>Ver todas</button>}</div>
  {mode==='observed'&&snapshot&&<div className="bn-wave-legend">
   <span>Visão contínua · {genesis||visual?.status||'sem dados'}{Number.isFinite(visual?.age_ms)?' · última leitura há '+(visual.age_ms/1000).toFixed(1)+' s':''}</span>
   <span>{visualField?'Peso visual amortecido · '+(100*visualField.activation).toFixed(1)+'%':'Sem vetor visual ativo'}</span>
   {visualField&&<button onClick={()=>{setDomain('active');setGroup('vision');setSelected('visual_peripheral');setScope('single');setInspect('visual_peripheral');}}>Isolar visão</button>}
  </div>}
  {mode==='observed'&&<div className="bn-wave-legend"><span>Disponibilidade: {activity.length} fontes de atividade · {fhrrCount} operações FHRR com amostras · {measured.filter(s=>s.points.length).length} sinais medidos</span>{domain!=='active'&&<button onClick={()=>{setDomain('active');setScope(projection==='3d'?'terrain':'all');setGroup('total');setSelected('active_total');setPickedPeak(null);}}>Ver campo ativo</button>}{domain!=='fhrr'&&<button onClick={()=>{setDomain('fhrr');setScope(projection==='3d'?'terrain':'all');setGroup('association');setSelected('binding');setPickedPeak(null);}}>Ver fasores reais</button>}{domain!=='activity'&&<button onClick={()=>{setDomain('activity');setScope(projection==='3d'?'terrain':'all');setGroup('vision');setSelected('visual_roi');setPickedPeak(null);}}>Ver registros reais</button>}</div>}
  <div className="bn-wave-meta"><strong>{mode==='demo'?'DEMONSTRAÇÃO — não representa atividade do Kernel':error||(useActive?'Campo ativo experimental calculado no Kernel; não é uma onda física.':useSignals?'Medições reais pontuais; lacunas não são zeros.':useActivity?'Registros reais retidos por intervalo de 500 ms; não são ondas físicas.':'Amostras FHRR reais por operação; não são frequências temporais.')}</strong><span>{axisDescription}</span></div>
  {useActivity&&<details className="bn-wave-analysis" open={undefined}><summary>Identificação de picos · {visible.length} canais</summary><div className="bn-wave-channels">{visible.map(c=><article key={c.id}><i style={{background:colors[c.id]}}/><b>{c.label}</b><span>{c.source==='temporal_receipts'?'Recibos do produtor':'Eventos da ponte'} · contagem de eventos, não intensidade sensorial</span>{c.peaks.map(p=><small key={p.index}><button className="bn-wave-peak-link" onClick={()=>setPickedPeak({id:c.id,label:c.label,color:colors[c.id],peak:p})}>{p.value} evento(s)</button> · {p.age_start_ms/1000}–{p.age_end_ms/1000} s atrás · {Object.entries(p.states).map(([k,v])=>k+' ×'+v).join(', ')}</small>)}</article>)}</div></details>}
  {mode==='observed'&&<details className="bn-wave-analysis" open={useActive?true:undefined}><summary>Campo ativo · atenção, produtores e harmônicos</summary><ActiveWaveDetails snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Sinais medidos · visão e áudio</summary><MeasuredSignals snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Presente perceptivo · sincronização</summary><TemporalPresent snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Telemetria temporal · últimos 30 s</summary><EventTimeline snapshot={snapshot}/></details>}
  {mode==='observed'&&<details className="bn-wave-analysis"><summary>Detalhes dos canais · {visible.length}</summary><div className="bn-wave-channels">{visible.map(c=><article key={c.id}><i style={{background:colors[c.id]}}/><b>{labels[c.id]}</b><span>{useSignals?c.points.length+' amostras medidas · '+c.unit:useActivity?'60 intervalos de 500 ms · histórico limitado':c.dimensions+' dimensões · '+c.real.length+' amostras'}</span><small>{Math.round(c.age_ms)} ms na última leitura · seq {c.sequence}{c.age_ms>3000?' · histórico':''}</small></article>)}</div></details>}
 </section>;
}

