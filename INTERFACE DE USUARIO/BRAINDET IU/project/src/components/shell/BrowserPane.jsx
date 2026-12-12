import YouTubeObservation from './YouTubeObservation';
import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {addressTarget,fixedSites,createReceiptFence} from './browserNavigation.mjs';
import DocumentReader from './DocumentReader';
import PerceptionMap from './PerceptionMap';
let revision=0;

export default function BrowserPane({chatId,tab,kernel,onTitle,onClose,onBackChat,recentSites=[],onVisit,onClearRecent,chatOpen=false,onToggleChat,nativePeek=false,overlayMessages=[],onSendChat,pendingChat=false}){
 const area=useRef(null),alive=useRef(true);
 const fence=useRef(null);
 if(!fence.current)fence.current=createReceiptFence();
 const peekRef=useRef(null);
 peekRef.current=nativePeek?overlayMessages.slice(-2).map(m=>({role:m.role,text:String(m.text||'').slice(0,900)})):null;
 const overlayPayload=()=>({native_overlay:peekRef.current,overlay_revision:++revision});
 const [chatDraft,setChatDraft]=useState('');
 const [target,setTarget]=useState(tab.url||'');
 const [address,setAddress]=useState(tab.url||'');
 const [state,setState]=useState({status:tab.url?'INITIALIZING':'START'});
 const [error,setError]=useState('');
 const [preview,setPreview]=useState(false);
 const [toolsOpen,setToolsOpen]=useState(false);
 const [showFusion,setShowFusion]=useState(false);
 const [showMap,setShowMap]=useState(false);
 const [visualPreview,setVisualPreview]=useState(null);
 const [visualError,setVisualError]=useState('');
 const capture=state.visual_capture;
 const currentCaptureId=capture?.status==='OBSERVED'?capture.capture_id:null;
 useEffect(()=>{setVisualPreview(null);setVisualError('');},[currentCaptureId]);
 const viewCapture=async()=>{
   if(!currentCaptureId)return;
   if(visualPreview?.id===currentCaptureId){setVisualPreview(null);return;}
   const id=currentCaptureId;
   try{const r=await kernel.call('browser_tab','capture_preview',tab.id,{capture_id:id});
       if(!alive.current)return;
       if(r?.ok&&r.capture_id===id&&typeof r.preview==='string')setVisualPreview({id,data:r.preview});
       else setVisualError(r?.error||'Prévia indisponível.');
   }catch{if(alive.current)setVisualError('Ponte visual indisponível.');}
 };
 const loadedUrl=useRef('');
 const dirty=useRef(false),busy=useRef(false),lastRect=useRef(''),lastUrl=useRef(tab.url||'');
 const apply=(r,ticket,read=false)=>{
   if(!alive.current||!fence.current.current(ticket)||r?.stale)return false;
   if(!r?.ok){
     if(read)setState({status:'UNAVAILABLE',error:r?.error||'Host indisponível.'});
     else setError(r?.error||'Host indisponível.');
     return false;
   }
   setState(r);
   if(r.status==='LOADED'&&r.url&&loadedUrl.current!==r.url){loadedUrl.current=r.url;onVisit?.(r.url);}
   if(r.url){
     if(!dirty.current&&!busy.current)setAddress(r.url);
     if(r.url!==lastUrl.current){lastUrl.current=r.url;try{onTitle(tab.id,new URL(r.url).hostname,r.url)}catch{}}
   }
   return true;
 };
 useLayoutEffect(()=>{
   alive.current=true;
   if(!target)return ()=>{alive.current=false;fence.current.invalidate();};
   let live=true,frame=0,polling=false;
   const show=()=>{
     if(!live||!area.current||busy.current)return;
     const r=area.current.getBoundingClientRect(),w=window.innerWidth,h=window.innerHeight;
     if(w<1||h<1||r.width<24||r.height<24)return;
     const rect=[Math.max(0,r.left/w),Math.max(0,r.top/h),Math.min(1,r.right/w),Math.min(1,r.bottom/h)];
     const sig=JSON.stringify([rect,w,h,window.devicePixelRatio]);
     if(sig===lastRect.current)return;
     lastRect.current=sig;
     const ticket=fence.current.issue();
     kernel.call('browser_tab','show',tab.id,{url:target,rect,revision:++revision,...overlayPayload()})
       .then(r=>{if(live)apply(r,ticket,true)})
       .catch(()=>{if(live)apply({ok:false,error:'Ponte do navegador indisponível.'},ticket,true)});
   };
   const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(show)};
   const observer=new ResizeObserver(schedule);
   observer.observe(area.current);observer.observe(document.documentElement);
   window.addEventListener('resize',schedule);
   const poll=setInterval(async()=>{
     if(!live||polling||busy.current)return;
     polling=true;
     const ticket=fence.current.issue();
     try{const r=await kernel.call('browser_tab','status',tab.id,overlayPayload());
       if(live&&apply(r,ticket,true)&&r.visible===false&&r.status!=='UNAVAILABLE'){lastRect.current='';schedule();}}
     catch{if(live)apply({ok:false,error:'Consulta do navegador indisponível.'},ticket,true);}
     finally{polling=false;}
   },1200);
   lastRect.current='';schedule();
   return ()=>{
     live=false;alive.current=false;fence.current.invalidate();observer.disconnect();clearInterval(poll);cancelAnimationFrame(frame);
     window.removeEventListener('resize',schedule);
     kernel.call('browser_tab','hide',tab.id,{revision:++revision});
   };
 },[tab.id,target,kernel.call,nativePeek]);
 const command=async(action,payload={})=>{
   if(busy.current)return;
   busy.current=true;setError('');
   const ticket=fence.current.issue();
   try{const r=await kernel.call('browser_tab',action,tab.id,payload);
       if(alive.current&&fence.current.current(ticket)&&r?.ok&&!r.stale&&action==='navigate'){dirty.current=false;setAddress(payload.url);}
       apply(r,ticket);
   }catch{if(alive.current&&fence.current.current(ticket))setError('Comando não confirmado pela ponte.');}
   finally{busy.current=false;}
 };
 const submit=value=>{
   setError('');
   try{
     const url=addressTarget(value);
     setAddress(url);dirty.current=false;
     if(!target){lastUrl.current=url;onTitle(tab.id,new URL(url).hostname,url);setTarget(url);setState({status:'INITIALIZING'});}
     else if(state.ready){dirty.current=true;command('navigate',{url});}
     else{dirty.current=true;setError('Aguarde a inicialização da aba ou feche e abra novamente.');}
   }catch(e){setError(e.message);}
 };
 useEffect(()=>{
   if(!target&&tab.url){
     lastUrl.current=tab.url;dirty.current=false;
     setAddress(tab.url);setTarget(tab.url);setState({status:'INITIALIZING'});
   }
 },[target,tab.url]);
 const observation=state.observation;
 return <section className="bn-browser-pane">
   <div className="bn-browser-toolbar"><form className="bn-browser-address" onSubmit={e=>{e.preventDefault();submit(address);}}>
     <button type="button" title="Voltar" aria-label="Voltar" disabled={!state.can_back} onClick={()=>command('back')}>←</button>
     <button type="button" title="Avançar" aria-label="Avançar" disabled={!state.can_forward} onClick={()=>command('forward')}>→</button>
     <button type="button" title="Recarregar" aria-label="Recarregar" disabled={!state.ready} onClick={()=>command('reload')}>↻</button>
     <input aria-label="Endereço ou pesquisa" type="text" value={address} placeholder="Digite um endereço ou pesquise na web" onChange={e=>{dirty.current=true;setAddress(e.target.value);}}/>
     <button type="submit">Ir</button>
     <button type="button" disabled={!state.ready} onClick={()=>command('stop')}>Parar</button>
   </form><button type="button" className="bn-browser-chat-toggle" aria-pressed={chatOpen} onClick={onToggleChat}>{nativePeek?"Expandir chat":chatOpen?"Ocultar chat":"Conversar"}</button><button type="button" className="bn-back-chat" onClick={onBackChat}>Voltar à conversa</button><button type="button" className="bn-browser-close" aria-label="Fechar somente navegador" onClick={onClose}>×</button></div>
   <div className="bn-browser-state" role="status">{target?'Chromium · '+(state.status||'INITIALIZING'):'Nova aba · página inicial local'} {error||state.error?' — '+(error||state.error):''}{nativePeek&&state.overlay_status==='UNAVAILABLE'?' — Sobreposição nativa indisponível; use Expandir chat.':''}{state.browser_goal_sequence?.detail?' — Objetivo: '+state.browser_goal_sequence.detail:''}{state.browser_task_progress?.detail?' — Tarefa: '+state.browser_task_progress.detail:''}</div>
   {!target?<div className="bn-browser-start"><h1>BRAINNET Web</h1><p>Pesquise na internet ou digite um endereço na barra acima.</p><div className="bn-browser-shortcuts">{fixedSites.map(([name,url])=><button key={name} onClick={()=>submit(url)}>{name}</button>)}</div><small>Nenhuma conexão é feita até você iniciar a navegação.</small><section className="bn-browser-recents"><header><strong>Acessos recentes</strong><button type="button" onClick={onClearRecent} disabled={!recentSites.length}>Limpar</button></header>{recentSites.length?<div className="bn-browser-shortcuts">{recentSites.map(site=><button key={site.url} onClick={()=>submit(site.url)}>{site.label}</button>)}</div>:<small>Nenhum acesso nesta sessão.</small>}<small>Somente domínios carregados nesta sessão; caminhos e pesquisas não são registrados.</small></section></div>:<>
   <YouTubeObservation key={JSON.stringify([chatId,state.url,state.generation])} chatId={chatId} state={state} tabId={tab.id} kernel={kernel}/>
   <div style={{fontSize:12,flexShrink:0}}>
     Perfil persistente · <button type="button" disabled={!state.ready||state.extension_status==='PENDING'} onClick={()=>command('extension_install')}>Instalar extensão local</button>
     {state.extension_status==='PENDING'?' · Instalando…':state.extension_status==='INSTALLED'?' · Extensão instalada':state.extension_status==='FAILED'?' · Falha na instalação':''}
   </div>
   <div className="bn-perception-summary">
     <button type="button" aria-expanded={toolsOpen} onClick={()=>setToolsOpen(v=>!v)}>Percepção {toolsOpen?'▴':'▾'}</button>
     <span>DOM: {observation?.status||'—'} · Visual: {capture?.status||'—'} · OCR: {state.fusion?.status||'—'}</span>
     <small>{state.auto_perception?'Automática · página autorizada':'Manual'}</small>
   </div>
   {toolsOpen&&<div className="bn-perception-menu">
     <div className="bn-browser-adapter">
       <button type="button" disabled={state.status!=='LOADED'||state.fusion?.status==='PENDING'||capture?.status==='PENDING'} onClick={()=>command('fuse_viewport',{authorized:true})}>Observar página (DOM + OCR)</button>
       <button type="button" disabled={state.status!=='LOADED'&&!state.auto_perception} onClick={()=>command(state.auto_perception?'perception_auto_off':'perception_auto_on',{authorized:true})}>{state.auto_perception?'Parar percepção automática':'Ativar percepção automática'}</button>
       <small>Somente esta URL pública. Atualiza a cada 30 s enquanto visível; reutiliza OCR apenas em capturas idênticas.</small>
     </div>
     <div className="bn-browser-adapter">
       <button type="button" disabled={state.status!=='LOADED'} onClick={()=>command('observe')}>Apenas DOM</button>
       {observation?.status==='OBSERVED'&&<><span>{observation.char_count} caracteres · {observation.block_count} blocos</span><button type="button" onClick={()=>setPreview(v=>!v)}>{preview?'Ocultar leitura':'Ver leitura'}</button></>}
       <button type="button" disabled={state.status!=='LOADED'||capture?.status==='PENDING'||state.fusion?.status==='PENDING'} onClick={()=>command('capture_viewport',{authorized:true})}>Apenas captura</button>
       {capture?.status==='OBSERVED'&&<><span>{capture.width} × {capture.height} · {capture.elapsed_ms} ms</span><button type="button" onClick={viewCapture}>{visualPreview?.id===currentCaptureId?'Ocultar captura':'Ver captura'}</button></>}
       {capture&&<button type="button" onClick={()=>{setVisualPreview(null);command('capture_clear');}}>Descartar captura</button>}
       {state.fusion?.ocr_rows&&<button type="button" onClick={()=>setShowFusion(v=>!v)}>{showFusion?'Ocultar OCR':'Ver OCR'}</button>}
       <button type="button" onClick={()=>setShowMap(v=>!v)}>{showMap?'Ocultar mapa':'Mapa de controles'}</button>
       <button type="button" disabled={!state.auto_observe} onClick={()=>command('observe_off')}>Revogar leitura</button>
     </div>
     <div className="bn-browser-adapter">
       <small>DOM {state.adapter_version||'—'} · {state.fusion?.stage||state.fusion?.status||'sem análise'}</small>
       {state.fusion?.ocr_calls!==undefined&&<span>{state.fusion.dom_count} caixas DOM · {state.fusion.ocr_calls} OCR · {state.fusion.ocr_pixels} pixels · {state.fusion.duplicates} duplicatas · {state.fusion.controls?.length||0} controles · {state.fusion.reused_exact?'OCR reutilizado · ':''}0 chamadas LLM</span>}
       {(capture?.error||visualError||state.fusion?.error)&&<small role="alert">{capture?.error||visualError||state.fusion?.error}</small>}
     </div>
   </div>}
   {showMap&&<PerceptionMap fusion={state.fusion} kernel={kernel} tabId={tab.id}/>}
   {visualPreview&&visualPreview.id===currentCaptureId&&<figure className="bn-native-capture"><img alt="Prévia da captura nativa do viewport no instante solicitado" src={'data:image/jpeg;base64,'+visualPreview.data}/><figcaption>Instantâneo anterior à abertura da prévia, não tela ao vivo.</figcaption></figure>}
   {showFusion&&state.fusion?.ocr_rows&&<section className="bn-fusion-result"><strong>Texto visual complementar · amostra</strong>
      {state.fusion.ocr_rows.length?state.fusion.ocr_rows.map((r,i)=><div key={i}><small>OCR · {(r.confidence*100).toFixed(0)}% · [{r.rect.join(', ')}]</small><p>{r.text}</p></div>):<small>Nenhum texto complementar nesta amostra.</small>}
      <small>Coordenadas da captura, não do desktop. UIA ainda não integrado.</small>
   </section>}
   {preview&&observation?.status==='OBSERVED'&&<DocumentReader key={observation.observation_id} observation={observation} kernel={kernel} tabId={tab.id}/>}
   <div ref={area} className="bn-browser-slot"><p>{state.status==='UNAVAILABLE'||error?'Confira o estado do navegador.':'Inicializando área nativa do navegador…'}</p></div>
   {nativePeek&&<div className="bn-native-peek-composer"><form onSubmit={ev=>{ev.preventDefault();const text=chatDraft.trim();if(!text||pendingChat||!onSendChat)return;setChatDraft('');onSendChat(text);}}>
     <input aria-label="Mensagem para BRAINNET" placeholder="Mensagem para BRAINNET…" value={chatDraft} onChange={ev=>setChatDraft(ev.target.value)} maxLength={12000}/>
     <button type="submit" disabled={pendingChat||!chatDraft.trim()} aria-label="Enviar mensagem">↑</button>
   </form></div>}
   </>}
 </section>;
}
