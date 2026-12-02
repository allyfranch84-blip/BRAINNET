import React,{useLayoutEffect,useRef,useState} from 'react';
import {addressTarget,fixedSites} from './browserNavigation.mjs';
let revision=0;

export default function BrowserPane({tab,kernel,onTitle,onClose,onBackChat,recentSites=[],onVisit,onClearRecent}){
 const area=useRef(null),alive=useRef(true);
 const [target,setTarget]=useState(tab.url||'');
 const [address,setAddress]=useState(tab.url||'');
 const [state,setState]=useState({status:tab.url?'INITIALIZING':'START'});
 const [error,setError]=useState('');
 const [preview,setPreview]=useState(false);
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
   <div className="bn-browser-adapter"><button type="button" disabled={state.status!=='LOADED'} onClick={()=>command('observe')}>Ler página pública</button><button type="button" disabled={!state.auto_observe} onClick={()=>command('observe_off')}>Parar leitura automática</button><span>Adaptador DOM {state.adapter_version||'—'} · {observation?.status||'sem leitura'}</span>{observation?.status==='OBSERVED'&&<><span>{observation.text_excerpt.length} caracteres · {observation.links.length} links</span><button type="button" onClick={()=>setPreview(v=>!v)}>{preview?'Ocultar leitura':'Ver leitura'}</button></>}</div>
   {preview&&observation?.status==='OBSERVED'&&<div className="bn-browser-observation"><strong>{observation.title}</strong><p>{observation.text_excerpt||'Sem texto extraído.'}</p><small>{observation.links.length} links identificados. Observação, não validação factual.</small></div>}
   <div ref={area} className="bn-browser-slot"><p>{state.status==='UNAVAILABLE'||error?'Confira o estado do navegador.':'Inicializando área nativa do navegador…'}</p></div>
   </>}
 </section>;
}
