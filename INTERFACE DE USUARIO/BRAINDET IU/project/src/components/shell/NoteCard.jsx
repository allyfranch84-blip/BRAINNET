import React,{useState} from 'react';
import {AnimatePresence,motion} from 'framer-motion';
import RichText from './RichText';

export default function NoteCard({reference,kernel,onOpen}){
 const [asking,setAsking]=useState(false),[full,setFull]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function show(){setBusy(true);setError('');try{const r=await kernel.call('workspace_note_get',reference.id);
    if(!r?.ok)throw Error(r?.error||'Nota indisponível');
    setFull(r.note);setAsking(false);
 }catch(e){setError(String(e.message||e));}finally{setBusy(false);}}
 return <div className="bn-note-card">
   <button className="bn-link" onClick={()=>onOpen(reference.id,reference.title)}>▤ {reference.title}</button>
   <small>Revisão {reference.revision} · prévia da nota</small>
   <RichText text={reference.preview||'*Nota vazia.*'} kernel={kernel}/>
   <button onClick={()=>full?setFull(null):setAsking(true)}>{full?'Recolher nota':'Mostrar nota inteira no chat?'}</button>
   <AnimatePresence>{asking&&<motion.div role="dialog" aria-label="Mostrar nota inteira no chat?" initial={{opacity:0,y:-6}} animate={{opacity:1,y:0}} exit={{opacity:0,y:-6}} className="bn-note-confirm">
      <strong>Mostrar nota inteira no chat?</strong><small>A versão atual será consultada no banco local.</small><div className="bn-actions"><button disabled={busy} onClick={show}>Mostrar</button><button disabled={busy} onClick={()=>setAsking(false)}>Cancelar</button></div>
   </motion.div>}</AnimatePresence>
   {error&&<small role="alert">{error}</small>}
   {full&&<div className="bn-note-full"><small>Revisão atual {full.revision}{full.revision!==reference.revision?' · alterada desde a mensagem':''}</small><RichText text={full.body||'*Nota vazia.*'} kernel={kernel}/></div>}
 </div>;
}
