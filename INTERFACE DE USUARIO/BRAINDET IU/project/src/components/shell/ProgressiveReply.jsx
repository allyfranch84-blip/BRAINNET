import React,{useEffect,useRef,useState} from "react";
import RichText from "./RichText";
import {nextVisibleText} from "./moacStream.mjs";

// Presentation only. Never blocks the kernel, never reveals text that has
// not arrived, and does not overwrite the archived authoritative answer.
export default function ProgressiveReply({text,initial="",startedAt,initialFirstMs,onFrame,live=false,...richProps}){
  const target=useRef(text);
  target.current=text;
  const [shown,setShown]=useState(initial);
  const displayed=useRef(initial);
  const frame=useRef(null);
  const callback=useRef(onFrame);
  callback.current=onFrame;
  const [firstMs,setFirstMs]=useState(initialFirstMs??null);
  const first=useRef(initialFirstMs??null);
  const firstPaint=useRef(null);

  useEffect(()=>{
    const tick=()=>{
      frame.current=null;
      const reduced=window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches||document.hidden;
      const next=nextVisibleText(displayed.current,target.current,reduced);
      if(next!==displayed.current){displayed.current=next;setShown(next);}
      if(next!==target.current)frame.current=requestAnimationFrame(tick);
    };
    if(frame.current===null && displayed.current!==target.current)frame.current=requestAnimationFrame(tick);
  },[text]);
  useEffect(()=>()=>{if(frame.current!==null)cancelAnimationFrame(frame.current);
    if(firstPaint.current!==null)cancelAnimationFrame(firstPaint.current);
    frame.current=null;firstPaint.current=null;},[]);
  useEffect(()=>{
    if(!shown)return;
    callback.current?.(shown,first.current);
    if(first.current===null&&Number.isFinite(startedAt)&&firstPaint.current===null){
      firstPaint.current=requestAnimationFrame(()=>{
        firstPaint.current=null;
        first.current=Math.max(0,performance.now()-startedAt);
        setFirstMs(first.current);
        callback.current?.(displayed.current,first.current);
      });
    }
  },[shown,startedAt]);
  return <>
    {shown&&<RichText text={shown} {...richProps}/>}
    {live&&shown&&<span className="bn-expression-caret" aria-hidden="true">▍</span>}
    {firstMs!==null&&<details className="bn-expression-timing"><summary>Tempo de exibição</summary>Primeira expressão GUI (aprox.): {Math.round(firstMs)} ms</details>}
  </>;
}
