import React,{useEffect,useState} from 'react';

export default function YouTubeObservation({chatId,state,tabId,kernel}){
 const [running,setRunning]=useState(false);
 const [reading,setReading]=useState('');
 const [description,setDescription]=useState('');
 const [draft,setDraft]=useState(null),[notes,setNotes]=useState([]);
 const [notice,setNotice]=useState('');
 const [skipped,setSkipped]=useState(0);
 const [speech,setSpeech]=useState('');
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
   let live=true,hearing=false,failures=0,timer,busy=false,next=0,last=-1;
   const args={authorized:true,audio:true,url,generation,session:Array.from(crypto.getRandomValues(new Uint8Array(18)),n=>n.toString(16).padStart(2,"0")).join("")};
   setDescription('');setReading('Aguardando reprodução…');
   setSkipped(0);setSpeech('Aguardando fala…');
   async function listen(frame){
     hearing=true;
     try{
       const r=await kernel.call('transcribe_video_audio',frame.pcm);
       if(!live)return;
       setSpeech(r?.status==='TRANSCRIBED'
         ? 'Fala estimada até '+frame.at+'s ('+r.seconds+'s de processamento) · '+r.text
         : 'Áudio · '+(r?.status||'indisponível'));
     }catch{if(live)setSpeech('Falha no transcritor local');}
     finally{hearing=false;}
   }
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
       if(!r?.ok){
         setReading(r?.status||'Leitura indisponível');
         if(++failures<=5)timer=setTimeout(poll,650);
         else {setDescription('Leitura interrompida. Pare e inicie novamente.');setSpeech('');}
         return;
       }
       failures=0;
       if(r.status==='WAITING')setReading('Aguardando vídeo em reprodução');
       if(['FRAME','PIXELS_UNAVAILABLE'].includes(r.status)){
         setReading(r.at+'s · '+(r.change!=null?'Variação RGB '+r.change+'% · ':'')+(r.caption?'Legenda do YouTube · '+r.caption:'Sem legenda visível')+
           (r.status==='PIXELS_UNAVAILABLE'?' · pixels bloqueados':''));
         if(r.audio==='UNAVAILABLE')setSpeech('Faixa de áudio indisponível');
         if(r.pcm){if(!hearing)listen(r);else setSkipped(n=>n+1);}
         if(r.jpeg&&!busy&&performance.now()>=next&&r.at!==last){last=r.at;infer(r);}
       }
       timer=setTimeout(poll,r.status==='PENDING'?150:850);
     }catch{if(live){setDescription('');setReading('Falha na ponte do navegador');}}
   }
   poll();
   return ()=>{live=false;clearTimeout(timer);kernel.call("video_observation",tabId,{...args,stop:true}).catch(()=>{});};
 },[running,available,url,generation,tabId,kernel.call]);
 if(!available)return null;
 const parsed=new URL(url);
 const id=parsed.searchParams.get('v')||parsed.pathname.split('/')[2];
 async function memory(note=null){
   const r=await kernel.call('video_note',chatId,id,note);
   if(!r?.ok){setNotice(r?.status||'H-MEM indisponível');return;}
   setNotes(r.notes);
   if(note)setDraft(null);
   setNotice(note?'Observação salva nesta conversa · não verificada':r.notes.length+' observações recuperadas');
 }
 return <div style={{flexShrink:0,maxHeight:122,overflow:'auto',fontSize:13,overflowWrap:'anywhere'}}>
   <button type="button" aria-pressed={running} onClick={()=>setRunning(v=>!v)}>{running?'Parar de assistir':'Assistir e descrever'}</button>
   <span> {running?reading:'Análise local · ative CC para acompanhar as falas'}</span>
   {running&&<><div>{speech} · Trechos descartados por atraso: {skipped}</div><div role="status">{description}</div></>}
   {chatId&&id&&<>
     {running&&<button type="button" onClick={()=>setDraft([reading,speech,description].filter(Boolean).join("\n").slice(0,1800))}>Revisar trecho</button>}
     <button type="button" onClick={()=>memory()}>Lembrar deste vídeo</button>
     {draft!==null&&<div><textarea aria-label="Observação não verificada" maxLength={1800} value={draft} onChange={e=>setDraft(e.target.value)}/>
       <button type="button" disabled={!draft.trim()} onClick={()=>memory(draft)}>Salvar no H-MEM desta conversa</button>
       <button type="button" onClick={()=>setDraft(null)}>Descartar</button></div>}
     <span>{notice}</span>{notes.map((n,i)=><p key={i}>{n}</p>)}
   </>}
 </div>;
}
