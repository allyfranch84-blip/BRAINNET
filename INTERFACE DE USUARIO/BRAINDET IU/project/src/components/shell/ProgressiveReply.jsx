import React,{useEffect,useRef,useState} from "react";
import RichText from "./RichText";
import {nextVisibleText} from "./moacStream.mjs";
import {createReplyPacer} from "./replyPacer.mjs";

// Presentation only. The authoritative text and stream reducer remain unchanged.
export default function ProgressiveReply({text,initial="",startedAt,initialFirstMs,onFrame,live=false,lite=false,...richProps}){
 const [shown,setShown]=useState(initial);
 const displayed=useRef(initial);
 const pacer=useRef(null);
 const callback=useRef(onFrame);callback.current=onFrame;
 const [firstMs,setFirstMs]=useState(initialFirstMs??null);
 const first=useRef(initialFirstMs??null);
 const [visible,setVisible]=useState(()=>!document.hidden);
 const [reduced,setReduced]=useState(()=>!!window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
 useEffect(()=>{
  const media=window.matchMedia?.("(prefers-reduced-motion: reduce)");
  const visibility=()=>setVisible(!document.hidden);
  const preference=()=>setReduced(!!media?.matches);
  document.addEventListener("visibilitychange",visibility);
  if(media?.addEventListener)media.addEventListener("change",preference);else media?.addListener?.(preference);
  visibility();preference();
  return ()=>{document.removeEventListener("visibilitychange",visibility);if(media?.removeEventListener)media.removeEventListener("change",preference);else media?.removeListener?.(preference);};
 },[]);
 useEffect(()=>{
  const instance=createReplyPacer({initial:displayed.current,requestFrame:fn=>requestAnimationFrame(fn),cancelFrame:id=>cancelAnimationFrame(id),advance:nextVisibleText,onText:next=>{displayed.current=next;setShown(next);}});
  pacer.current=instance;
  return ()=>{instance.dispose();pacer.current=null;};
 },[]);
 useEffect(()=>{
  pacer.current?.mode({visible:visible&&!document.hidden,immediate:lite||reduced});
  pacer.current?.update(text);
 },[visible,reduced,lite,text]);
 useEffect(()=>{
  if(!visible||document.hidden||!shown)return;
  callback.current?.(shown,first.current);
 },[shown,visible]);
 // Do not attribute hidden/offscreen time to an observed paint.
 // This remains an approximate frame timestamp, not pixel-level evidence.
 useEffect(()=>{
  if(!visible||document.hidden||!shown||first.current!==null||!Number.isFinite(startedAt))return;
  const id=requestAnimationFrame(()=>{
   if(document.hidden||first.current!==null)return;
   first.current=Math.max(0,performance.now()-startedAt);
   setFirstMs(first.current);
   callback.current?.(displayed.current,first.current);
  });
  return ()=>cancelAnimationFrame(id);
 },[!!shown,visible,startedAt]);
 return <>
  {shown&&<RichText text={shown} {...richProps}/>}
  {live&&shown&&visible&&<span className="bn-expression-caret" aria-hidden="true" style={lite||reduced?{animation:"none"}:undefined}>▍</span>}
  {firstMs!==null&&<small className="bn-expression-timing">Primeira expressão GUI (aprox.): {Math.round(firstMs)} ms</small>}
 </>;
}
