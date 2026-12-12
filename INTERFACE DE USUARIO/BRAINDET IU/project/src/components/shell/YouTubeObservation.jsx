import React,{useEffect,useState} from 'react';

export default function YouTubeObservation({state,tabId,kernel}){
 const [running,setRunning]=useState(false);
 const [reading,setReading]=useState('');
 const [description,setDescription]=useState('');
 const {url,generation,visible,status}=state;
 const available=visible && status==='LOADED' && /^https:\/\/(www\.|m\.)?youtube\.com\/(watch\?|shorts\/|live\/)/.test(url||'');
 useEffect(()=>{
   setRunning(false);setReading('');setDescription('');
 },[url,generation,tabId,available]);
 useEffect(()=>{
   if(!available)return;
   const request=e=>{e.preventDefault();setRunning(e.detail==='start');};
   window.addEventListener('bn-watch-current',request);
   return ()=>window.removeEventListener('bn-watch-current',request);
 },[available]);
 useEffect(()=>{
   if(!running||!available)return;
   let live=true,timer,busy=false,next=0,last=-1;
   const args={authorized:true,url,generation,session:crypto.randomUUID()};
   setDescription('');setReading('Aguardando reprodução…');
   async function infer(frame){
     busy=true;
     setDescription(old=>old||'Analisando quadro localmente…');
     try{
       const r=await kernel.call('describe_video_frame',frame.jpeg);
       if(['LOW_MEMORY','GAME_ACTIVE'].includes(r?.status)){
         next=performance.now()+30000;
         if(live)setDescription(r.status==='LOW_MEMORY'?'Visão pausada por pouca RAM disponível':'Visão pausada durante o CS2');
         return;
       }
       if(live)setDescription(r?.status==='DESCRIBED'
          ? 'Visão estimada em '+frame.at+'s ('+r.seconds+'s de processamento) · '+r.text
          : 'Visão indisponível · '+(r?.status||'sem resposta'));
     }catch{if(live)setDescription('Falha na inferência local.');}
     finally{busy=false;next=Math.max(next,performance.now()+5000);}
   }
   async function poll(){
     try{
       const r=await kernel.call('video_observation',tabId,{...args,infer:!busy&&performance.now()>=next});
       if(!live)return;
       if(!r?.ok){setDescription('');setReading(r?.status||'Leitura indisponível');return;}
       if(r.status==='WAITING')setReading('Aguardando vídeo em reprodução');
       if(['FRAME','PIXELS_UNAVAILABLE'].includes(r.status)){
         setReading(r.at+'s · '+(r.change!=null?'Variação RGB '+r.change+'% · ':'')+(r.caption?'Legenda do YouTube · '+r.caption:'Sem legenda visível')+
           (r.status==='PIXELS_UNAVAILABLE'?' · pixels bloqueados':''));
         if(r.jpeg&&!busy&&performance.now()>=next&&r.at!==last){last=r.at;infer(r);}
       }
       timer=setTimeout(poll,r.status==='PENDING'?150:850);
     }catch{if(live){setDescription('');setReading('Falha na ponte do navegador');}}
   }
   poll();
   return ()=>{live=false;clearTimeout(timer);};
 },[running,available,url,generation,tabId,kernel.call]);
 if(!available)return null;
 return <div style={{flexShrink:0,maxHeight:122,overflow:'auto',fontSize:13,overflowWrap:'anywhere'}}>
   <button type="button" aria-pressed={running} onClick={()=>setRunning(v=>!v)}>{running?'Parar de assistir':'Assistir e descrever'}</button>
   <span> {running?reading:'Análise local · ative CC para acompanhar as falas'}</span>
   {running&&<div role="status">{description}</div>}
 </div>;
}
