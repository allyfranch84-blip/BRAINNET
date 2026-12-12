import React,{useEffect,useState} from 'react';

export default function YouTubeObservation({chatId,state,tabId,kernel}){
 const [running,setRunning]=useState(false);
 const [reading,setReading]=useState('');
 const [description,setDescription]=useState('');
 const [draft,setDraft]=useState(null),[notes,setNotes]=useState([]);
 const [notice,setNotice]=useState('');
 const [skipped,setSkipped]=useState(0);
 const [speech,setSpeech]=useState('');
 const [light,setLight]=useState(true);
 const [question,setQuestion]=useState('');
 const [answer,setAnswer]=useState('');
 const [asking,setAsking]=useState(false);
 const pending=React.useRef(null);
 const {url,generation,visible,status}=state;
 const available=visible && status==='LOADED' && /^https:\/\/(www\.|m\.)?youtube\.com\/(watch\?|shorts\/|live\/)/.test(url||'');
 useEffect(()=>{
   setRunning(false);setReading('');setDescription('');
 },[url,generation,tabId,available]);
 useEffect(()=>{
   if(!available)return;
   const request=e=>{e.preventDefault();if(e.detail==='describe')setLight(false);setRunning(e.detail==='start'||e.detail==='describe');};
   window.addEventListener('bn-watch-current',request);
   return ()=>window.removeEventListener('bn-watch-current',request);
 },[available]);
 useEffect(()=>{
   if(!running||!available)return;
   let live=true,hearing=false,failures=0,timer,busy=false,next=0,last=-1,heard=null,epoch=0,previous=null;
   const args={authorized:true,audio:!light,url,generation,session:Array.from(crypto.getRandomValues(new Uint8Array(18)),n=>n.toString(16).padStart(2,"0")).join("")};
   setAnswer('');setAsking(false);
   setDescription('');setReading('Aguardando reprodução…');
   setSkipped(0);setSpeech(light?'':'Aguardando fala…');
   function resetSegment(){
     epoch++;heard=null;pending.current=null;last=-1;next=0;
     setSpeech('');setDescription('');setAsking(false);setAnswer('');
   }
   async function listen(frame){
     const segment=epoch;
     hearing=true;
     try{
       const r=await kernel.call('transcribe_video_audio',frame.pcm);
       if(!live||segment!==epoch)return;
       if(r?.status==='TRANSCRIBED')heard={at:frame.at,text:r.text};
       setSpeech(r?.status==='TRANSCRIBED'
         ? 'Fala estimada até '+frame.at+'s ('+r.seconds+'s de processamento) · '+r.text
         : 'Áudio · '+(r?.status||'indisponível'));
     }catch{if(live)setSpeech('Falha no transcritor local');}
     finally{hearing=false;}
   }
   async function infer(frame,ask){
     const segment=epoch;
     busy=true;
     if(ask)setAnswer('Analisando quadro de '+frame.at+'s…');
     else setDescription(old=>old||'Analisando quadro localmente…');
     try{
       const speechHint=heard&&frame.at>=heard.at&&frame.at-heard.at<10?'Fala até '+heard.at+'s: '+heard.text:'';
       const r=await kernel.call('describe_video_frame',frame.jpeg,ask||'',ask?[frame.caption,speechHint].filter(Boolean).join(' ').slice(0,800):'');
       if(!live||segment!==epoch)return;
       if(ask){
         setAnswer(r?.status==='DESCRIBED'?frame.at+'s · hipótese local ('+r.seconds+'s) · '+r.text:'Sem resposta · '+(r?.status||'falha local'));
         return;
       }
       if(['LOW_MEMORY','GAME_ACTIVE'].includes(r?.status)){
         next=performance.now()+30000;
         if(live)setDescription(r.status==='LOW_MEMORY'?'Visão pausada por pouca RAM disponível':'Visão pausada durante o CS2');
         return;
       }
       if(live)setDescription(r?.status==='DESCRIBED'
          ? 'Visão estimada em '+frame.at+'s ('+r.seconds+'s de processamento) · '+r.text
          : 'Visão indisponível · '+(r?.status||'sem resposta'));
     }catch{if(live&&segment===epoch)(ask?setAnswer:setDescription)('Falha na inferência local.');}
     finally{busy=false;if(live&&segment===epoch&&ask)setAsking(false);next=Math.max(next,performance.now()+5000);}
   }
   async function poll(){
     try{
       const ask=!busy&&pending.current;
       const r=await kernel.call('video_observation',tabId,{...args,question:!!ask,infer:!busy&&(!!ask||(!light&&performance.now()>=next))});
       if(!live)return;
       if(pending.current&&performance.now()>pending.current.until){
         pending.current=null;setAsking(false);setAnswer('Sem quadro disponível no prazo. Tente novamente durante a reprodução.');
       }
       if(!r?.ok){
         setReading(r?.status||'Leitura indisponível');
         if(++failures<=5)timer=setTimeout(poll,650);
         else {setRunning(false);setNotice('Leitura interrompida. Inicie novamente.');}
         return;
       }
       failures=0;
       if(r.status==='WAITING'){
         if(previous!==null){resetSegment();previous=null;}
         setReading('Aguardando vídeo em reprodução');
       }
       if(['FRAME','PIXELS_UNAVAILABLE'].includes(r.status)){
         if(previous!==null&&(r.at<previous||r.at-previous>4))resetSegment();
         previous=r.at;
         setReading(r.at+'s · '+(r.fps!=null?r.fps+' FPS de amostragem · pico de variação '+r.peak+'% · ':'')+(r.caption?'Legenda do YouTube · '+r.caption:'Sem legenda visível')+
           (r.status==='PIXELS_UNAVAILABLE'?' · pixels bloqueados':''));
         if(r.audio==='UNAVAILABLE')setSpeech('Faixa de áudio indisponível');
         if(r.pcm){if(!hearing)listen(r);else setSkipped(n=>n+1);}
         if(ask&&pending.current===ask&&r.jpeg){
           pending.current=null;last=r.at;infer(r,ask.text);
         }else if(!light&&r.jpeg&&!busy&&performance.now()>=next&&r.at!==last){last=r.at;infer(r);}
       }
       timer=setTimeout(poll,r.status==='PENDING'?150:850);
     }catch{if(live){setRunning(false);setNotice('Falha na ponte do navegador');}}
   }
   poll();
   return ()=>{live=false;pending.current=null;clearTimeout(timer);kernel.call("video_observation",tabId,{...args,stop:true}).catch(()=>{});};
 },[running,available,url,generation,tabId,kernel.call,light]);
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
   <button type="button" aria-pressed={running} onClick={()=>setRunning(v=>!v)}>{running?'Parar de assistir':light?'Acompanhar vídeo':'Assistir e descrever'}</button>
   <span> {running?reading:'Análise local · ative CC para acompanhar as falas'}</span>
   <label> <input type="checkbox" checked={light} onChange={e=>setLight(e.target.checked)}/> Leve · só analisar com IA quando eu perguntar</label>
   {running&&<>{!light&&<div>{speech} · Trechos descartados por atraso: {skipped}</div>}<div role="status">{description}</div>
     <form onSubmit={e=>{
       e.preventDefault();if(asking||!question.trim())return;
       pending.current={text:question.trim(),until:performance.now()+12000};
       setAsking(true);setAnswer('Aguardando próximo quadro disponível…');
     }}>
       <input aria-label="Pergunta sobre o vídeo" maxLength={400} style={{width:'65%',color:'inherit',background:'transparent'}} placeholder="Pergunte sobre o quadro atual…" value={question} onChange={e=>setQuestion(e.target.value)}/>
       <button type="submit" disabled={asking||!question.trim()}>Perguntar</button>
       <div role="status">{answer}</div>
     </form></>}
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
