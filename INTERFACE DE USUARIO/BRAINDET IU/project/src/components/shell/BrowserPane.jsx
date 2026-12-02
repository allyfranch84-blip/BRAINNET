import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {addressTarget,fixedSites} from './browserNavigation.mjs';
import DocumentReader from './DocumentReader';
let revision=0;

export default function BrowserPane({tab,kernel,onTitle,onClose,onBackChat,recentSites=[],onVisit,onClearRecent}){
 const area=useRef(null),alive=useRef(true);
 const [target,setTarget]=useState(tab.url||'');
 const [address,setAddress]=useState(tab.url||'');
 const [state,setState]=useState({status:tab.url?'INITIALIZING':'START'});
 const [error,setError]=useState('');
 const [preview,setPreview]=useState(false);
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
 const apply=r=>{
   if(!alive.current||r?.stale)return;
   if(!r?.ok){setError(r?.error||'Host indisponível.');return;}
   setState(r);
   if(r.status==='LOADED'&&r.url&&loadedUrl.current!==r.url){loadedUrl.current=r.url;onVisit?.(r.url);}
   if(r.url){
     if(!dirty.current&&!busy.current)setAddress(r.url);
     if(r.url!==lastUrl.current){lastUrl.current=r.url;try{onTitle(tab.id,new URL(r.url).hostname,r.url)}catch{}}
   }
 };
 useLayoutEffect(()=>{
   alive.current=true;
   if(!target)return ()=>{alive.current=false;};
   let live=true,frame=0,polling=false;
   const show=()=>{
     if(!live||!area.current||busy.current)return;
     const r=area.current.getBoundingClientRect(),w=window.innerWidth,h=window.innerHeight;
     if(w<1||h<1||r.width<24||r.height<24)return;
     const rect=[Math.max(0,r.left/w),Math.max(0,r.top/h),Math.min(1,r.right/w),Math.min(1,r.bottom/h)];
     const sig=JSON.stringify([rect,w,h,window.devicePixelRatio]);
     if(sig===lastRect.current)return;
     lastRect.current=sig;
     kernel.call('browser_tab','show',tab.id,{url:target,rect,revision:++revision}).then(r=>{if(live)apply(r)});
   };
   const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(show)};
   const observer=new ResizeObserver(schedule);
   observer.observe(area.current);observer.observe(document.documentElement);
   window.addEventListener('resize',schedule);
   const poll=setInterval(async()=>{
     if(!live||polling||busy.current)return;
     polling=true;
     try{const r=await kernel.call('browser_tab','status',tab.id,{});
       if(live&&r?.ok){apply(r);if(r.visible===false&&r.status!=='UNAVAILABLE'){lastRect.current='';schedule();}}}
     finally{polling=false;}
   },1200);
   lastRect.current='';schedule();
   return ()=>{
     live=false;alive.current=false;observer.disconnect();clearInterval(poll);cancelAnimationFrame(frame);
     window.removeEventListener('resize',schedule);
     kernel.call('browser_tab','hide',tab.id,{revision:++revision});
   };
 },[tab.id,target,kernel.call]);
 const command=async(action,payload={})=>{
   if(busy.current)return;
   busy.current=true;setError('');
   try{const r=await kernel.call('browser_tab',action,tab.id,payload);
       if(alive.current&&r?.ok&&action==='navigate'){dirty.current=false;setAddress(payload.url);}
       apply(r);
   }finally{busy.current=false;}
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
 const observation=state.observation;
 return <section className="bn-browser-pane">
   <div className="bn-browser-toolbar"><form className="bn-browser-address" onSubmit={e=>{e.preventDefault();submit(address);}}>
     <button type="button" title="Voltar" aria-label="Voltar" disabled={!state.can_back} onClick={()=>command('back')}>←</button>
     <button type="button" title="Avançar" aria-label="Avançar" disabled={!state.can_forward} onClick={()=>command('forward')}>→</button>
     <button type="button" title="Recarregar" aria-label="Recarregar" disabled={!state.ready} onClick={()=>command('reload')}>↻</button>
     <input aria-label="Endereço ou pesquisa" type="text" value={address} placeholder="Digite um endereço ou pesquise na web" onChange={e=>{dirty.current=true;setAddress(e.target.value);}}/>
     <button type="submit">Ir</button>
     <button type="button" disabled={!state.ready} onClick={()=>command('stop')}>Parar</button>
   </form><button type="button" className="bn-back-chat" onClick={onBackChat}>Voltar à conversa</button><button type="button" className="bn-browser-close" aria-label="Fechar somente navegador" onClick={onClose}>×</button></div>
   <div className="bn-browser-state" role="status">{target?'Chromium · '+(state.status||'INITIALIZING'):'Nova aba · página inicial local'} {error||state.error?' — '+(error||state.error):''}</div>
   {!target?<div className="bn-browser-start"><h1>BRAINNET Web</h1><p>Pesquise na internet ou digite um endereço na barra acima.</p><div className="bn-browser-shortcuts">{fixedSites.map(([name,url])=><button key={name} onClick={()=>submit(url)}>{name}</button>)}</div><small>Nenhuma conexão é feita até você iniciar a navegação.</small><section className="bn-browser-recents"><header><strong>Acessos recentes</strong><button type="button" onClick={onClearRecent} disabled={!recentSites.length}>Limpar</button></header>{recentSites.length?<div className="bn-browser-shortcuts">{recentSites.map(site=><button key={site.url} onClick={()=>submit(site.url)}>{site.label}</button>)}</div>:<small>Nenhum acesso nesta sessão.</small>}<small>Somente domínios carregados nesta sessão; caminhos e pesquisas não são registrados.</small></section></div>:<>
   <div className="bn-browser-adapter"><button type="button" disabled={state.status!=='LOADED'} onClick={()=>command('observe')}>Ler página pública</button><button type="button" disabled={!state.auto_observe} onClick={()=>command('observe_off')}>Parar leitura automática</button><span>Adaptador DOM {state.adapter_version||'—'} · {observation?.status||'sem leitura'}</span>{observation?.status==='OBSERVED'&&<><span>{observation.char_count} caracteres · {observation.block_count} blocos · {observation.link_count} links</span><button type="button" onClick={()=>setPreview(v=>!v)}>{preview?'Ocultar leitura':'Ver leitura'}</button></>}</div>
   <div className="bn-browser-adapter bn-capture-toolbar">
     <button type="button" disabled={state.status!=='LOADED'||capture?.status==='PENDING'} onClick={()=>{setVisualPreview(null);setVisualError('');command('capture_viewport',{authorized:true});}}>Capturar página visível</button>
     <span>Captura nativa · {capture?.status||'sem captura'}</span>
     {capture?.status==='OBSERVED'&&<><span>{capture.width} × {capture.height} · {capture.elapsed_ms} ms · {(capture.png_bytes/1024).toFixed(0)} KiB</span><button type="button" onClick={viewCapture}>{visualPreview?.id===currentCaptureId?'Ocultar captura':'Ver captura'}</button></>}
     {capture&&<button type="button" onClick={()=>{setVisualPreview(null);command('capture_clear');}}>Descartar captura</button>}
     {(capture?.error||visualError)&&<span role="alert">{capture?.error||visualError}</span>}
     <small>Somente página pública visível; não use em conteúdo privado. Sem gravação ou LLM.</small>
   </div>
   {visualPreview&&visualPreview.id===currentCaptureId&&<figure className="bn-native-capture"><img alt="Prévia da captura nativa do viewport no instante solicitado" src={'data:image/jpeg;base64,'+visualPreview.data}/><figcaption>Instantâneo anterior à abertura da prévia, não tela ao vivo. Expira em 60 segundos ou ao trocar de aba.</figcaption></figure>}
   <div className="bn-browser-adapter">
     <button type="button" disabled={state.status!=='LOADED'||state.fusion?.status==='PENDING'||capture?.status==='PENDING'} onClick={()=>command('fuse_viewport',{authorized:true})}>Analisar DOM + OCR</button>
     <span>Fusão · {state.fusion?.status||'sem análise'} {state.fusion?.stage||''}</span>
     {state.fusion?.ocr_calls!==undefined&&<span>{state.fusion.dom_count} caixas DOM · {state.fusion.ocr_calls} OCR · {state.fusion.ocr_pixels} pixels · {state.fusion.duplicates} duplicatas · 0 chamadas LLM</span>}
   </div>
   {state.fusion?.ocr_rows&&<section className="bn-fusion-result"><strong>Texto visual complementar · amostra</strong>
      {state.fusion.ocr_rows.length?state.fusion.ocr_rows.map((r,i)=><div key={i}><small>OCR · {(r.confidence*100).toFixed(0)}% · [{r.rect.join(', ')}]</small><p>{r.text}</p></div>):<small>Nenhum texto complementar confirmado nesta amostra.</small>}
      <small>Coordenadas da captura, não do desktop. DOM/OCR não verificam a verdade do conteúdo. UIA ainda não integrado.</small>
   </section>}
   {preview&&observation?.status==='OBSERVED'&&<DocumentReader key={observation.observation_id} observation={observation} kernel={kernel} tabId={tab.id}/>}
   <div ref={area} className="bn-browser-slot"><p>{state.status==='UNAVAILABLE'||error?'Confira o estado do navegador.':'Inicializando área nativa do navegador…'}</p></div>
   </>}
 </section>;
}
