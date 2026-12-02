import React,{useEffect,useRef,useState} from 'react';

// Monotonic revisions prevent late layout/hide calls from covering another tab.
let revision=0;
export default function BrowserPane({tab,kernel,onTitle}){
 const area=useRef(null);
 const [address,setAddress]=useState(tab.url);
 const [state,setState]=useState({status:'INITIALIZING'});
 const editing=useRef(false);
 const lastRect=useRef('');
 const apply=r=>{
   if(r?.stale)return;
   if(!r?.ok){setState({status:'UNAVAILABLE',error:r?.error||'Host indisponível.'});return;}
   setState(r);
   if(r.url&&!editing.current)setAddress(r.url);
   if(r.url)try{onTitle(tab.id,new URL(r.url).hostname)}catch{}
 };
 useEffect(()=>{
   let alive=true,frame=0;
   const show=()=>{
     if(!alive||!area.current)return;
     const r=area.current.getBoundingClientRect(),w=window.innerWidth,h=window.innerHeight;
     if(w<1||h<1||r.width<24||r.height<24)return;
     const rect=[Math.max(0,r.left/w),Math.max(0,r.top/h),Math.min(1,r.right/w),Math.min(1,r.bottom/h)];
     // A resize in native code hides the control immediately; refresh the slot
     // even if a resize preserves the same fractional geometry.
     const sig=JSON.stringify([rect,w,h,window.devicePixelRatio]);
     if(sig===lastRect.current)return;
     lastRect.current=sig;
     kernel.call('browser_tab','show',tab.id,{url:tab.url,rect,revision:++revision}).then(r=>{if(alive)apply(r)});
   };
   const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(show)};
   const observer=new ResizeObserver(schedule);
   observer.observe(area.current);observer.observe(document.documentElement);
   window.addEventListener('resize',schedule);
   const poll=setInterval(()=>{
     schedule();
     kernel.call('browser_tab','status',tab.id,{}).then(r=>{if(alive&&r?.ok){apply(r);if(r.visible===false&&r.status!=='UNAVAILABLE'){lastRect.current='';schedule();}}});
   },1200);
   lastRect.current='';schedule();
   return ()=>{
     alive=false;observer.disconnect();clearInterval(poll);cancelAnimationFrame(frame);
     window.removeEventListener('resize',schedule);
     kernel.call('browser_tab','hide',tab.id,{revision:++revision});
   };
 },[tab.id,kernel.call]);
 const command=async(action,payload={})=>apply(await kernel.call('browser_tab',action,tab.id,payload));
 return <section className="bn-browser-pane">
   <form className="bn-browser-toolbar" onSubmit={e=>{e.preventDefault();editing.current=false;command('navigate',{url:address.trim()});}}>
     <button type="button" title="Voltar" aria-label="Voltar" disabled={!state.can_back} onClick={()=>command('back')}>←</button>
     <button type="button" title="Avançar" aria-label="Avançar" disabled={!state.can_forward} onClick={()=>command('forward')}>→</button>
     <button type="button" title="Recarregar" aria-label="Recarregar" disabled={!state.ready} onClick={()=>command('reload')}>↻</button>
     <input aria-label="Endereço HTTPS" type="text" value={address} onFocus={()=>{editing.current=true}} onChange={e=>setAddress(e.target.value)} onBlur={()=>{editing.current=false}}/>
     <button disabled={!state.ready} type="submit">Ir</button>
     <button type="button" disabled={!state.ready} onClick={()=>command('stop')}>Parar</button>
   </form>
   <div className="bn-browser-state" role="status">Chromium · {state.status||'INITIALIZING'} {state.error?' — '+state.error:''} · sessão privada experimental</div>
   <div ref={area} className="bn-browser-slot"><p>{state.status==='UNAVAILABLE'?'Navegador indisponível neste host.':'Inicializando área nativa do navegador…'}</p></div>
 </section>;
}
