import React, {useEffect, useRef, useState} from "react";
import {createPortal} from "react-dom";

function wordRange(value, start, end) {
  if(start !== end) return {start,end,word:value.slice(start,end)};
  for(const match of value.matchAll(/[\p{L}][\p{L}'-]*/gu)){
    const a=match.index,b=a+match[0].length;
    if(a<=start&&start<=b)return {start:a,end:b,word:match[0]};
  }
  return {start,end,word:""};
}

export default function EditableChatInput({inputRef,value,onValueChange,...props}){
  const [menu,setMenu]=useState(null);
  const [status,setStatus]=useState("");
  const [suggestions,setSuggestions]=useState([]);
  const serial=useRef(0);
  const lastOpen=useRef(0);
  const menuRef=useRef(null);
  const alive=useRef(true);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;serial.current++;};},[]);
  const close=()=>{serial.current++;setMenu(null);};
  const open=e=>{
    if(e.type==="pointerup"&&e.button!==2)return;
    if(e.type==="contextmenu")e.preventDefault();
    if(Date.now()-lastOpen.current<150)return;
    lastOpen.current=Date.now();
    const input=inputRef.current;
    if(!input)return;
    const a=input.selectionStart??0,b=input.selectionEnd??a;
    const rect=input.getBoundingClientRect();
    const x=e.clientX||rect.left,y=e.clientY||rect.bottom;
    const snap={value:input.value,start:a,end:b,word:wordRange(input.value,a,b),
      x:Math.max(4,Math.min(x,window.innerWidth-240)),
      y:Math.max(4,Math.min(y,window.innerHeight-285))};
    const id=++serial.current;
    setMenu(snap);setSuggestions([]);setStatus("");
    const api=window.pywebview?.api;
    if(snap.word.word&&snap.word.word.length<=64&&typeof api?.shell_spelling_suggestions==="function"){
      setStatus("Consultando ortografia…");
      Promise.resolve(api.shell_spelling_suggestions(snap.word.word)).then(r=>{
        if(!alive.current||serial.current!==id)return;
        setSuggestions(r?.ok&&Array.isArray(r.suggestions)?r.suggestions.filter(s=>typeof s==="string").slice(0,5):[]);
        setStatus(r?.ok?"":r?.status==="DICTIONARY_UNAVAILABLE"?"Dicionário pt-BR indisponível":"Ortografia indisponível");
      }).catch(()=>{if(alive.current&&serial.current===id)setStatus("Ortografia indisponível");});
    }
  };
  useEffect(()=>{
    if(!menu)return;
    const outside=e=>{if(!menuRef.current?.contains(e.target)&&e.target!==inputRef.current)close();};
    const key=e=>{if(e.key==="Escape")close();};
    document.addEventListener("pointerdown",outside,true);
    document.addEventListener("keydown",key,true);
    window.addEventListener("blur",close);
    return()=>{document.removeEventListener("pointerdown",outside,true);document.removeEventListener("keydown",key,true);window.removeEventListener("blur",close);};
  },[menu,inputRef]);
  const unchanged=snap=>inputRef.current?.isConnected&&inputRef.current.value===snap.value;
  const select=(a,b)=>{const input=inputRef.current;input?.focus({preventScroll:true});input?.setSelectionRange(a,b);};
  const replace=(snap,a,b,text)=>{
    if(!unchanged(snap)){close();return;}
    onValueChange(snap.value.slice(0,a)+text+snap.value.slice(b));
    close();
    requestAnimationFrame(()=>select(a+text.length,a+text.length));
  };
  const copy=async cut=>{
    const snap=menu,id=serial.current;
    if(!snap||!unchanged(snap)||snap.start===snap.end)return;
    const selected=snap.value.slice(snap.start,snap.end);
    try{
      if(window.pywebview?.api?.copy_text){
        const r=await window.pywebview.api.copy_text(selected);
        if(!r?.ok)throw Error("copy");
      }else await navigator.clipboard.writeText(selected);
      if(!alive.current||serial.current!==id)return;
      if(cut)replace(snap,snap.start,snap.end,"");
      else{close();select(snap.start,snap.end);}
    }catch{if(alive.current&&serial.current===id)setStatus("Não foi possível copiar.");}
  };
  const paste=async()=>{
    const snap=menu,id=serial.current;
    if(!snap||!unchanged(snap))return;
    try{
      let text;
      if(window.pywebview?.api?.shell_paste_text){
        const r=await window.pywebview.api.shell_paste_text();
        if(!r?.ok||typeof r.text!=="string")throw Error("paste");
        text=r.text;
      }else text=await navigator.clipboard.readText();
      if(alive.current&&serial.current===id)replace(snap,snap.start,snap.end,text.replace(/[\r\n]+/g," "));
    }catch{if(alive.current&&serial.current===id)setStatus("Não foi possível colar. Use Ctrl+V.");}
  };
  const item=(label,fn,disabled=false)=> <button key={label} type="button" role="menuitem" disabled={disabled}
    onMouseDown={e=>e.preventDefault()} onClick={fn} style={{display:"block",width:"100%",padding:"7px 10px",
    textAlign:"left",borderRadius:6,opacity:disabled ? .45 : 1,cursor:disabled?"default":"pointer",color:"var(--text)"}}>{label}</button>;
  return <>
    <input {...props} ref={inputRef} lang="pt-BR" spellCheck value={value}
      onChange={e=>{if(menu)close();onValueChange(e.target.value);}} onContextMenu={open} onPointerUp={open}
      style={{...props.style,userSelect:"text",WebkitUserSelect:"text"}} />
    {menu&&createPortal(<div ref={menuRef} role="menu" aria-label="Edição de texto" onContextMenu={e=>e.preventDefault()}
      style={{position:"fixed",left:menu.x,top:menu.y,width:230,maxHeight:"calc(100vh - 8px)",overflowY:"auto",
        zIndex:2147483647,padding:5,borderRadius:10,background:"var(--cell,#20232c)",border:"1px solid var(--edge,#515563)",
        boxShadow:"0 12px 32px #0006",fontSize:13,color:"var(--text,#fff)"}}>
      {suggestions.map(s=>item(s,()=>replace(menu,menu.word.start,menu.word.end,s)))}
      {status&&<div role="status" style={{fontSize:11,padding:"5px 10px",opacity:.75}}>{status}</div>}
      {item("Recortar",()=>copy(true),menu.start===menu.end)}
      {item("Copiar",()=>copy(false),menu.start===menu.end)}
      {item("Colar",paste)}
      {item("Selecionar tudo",()=>{const length=menu.value.length;close();select(0,length);})}
    </div>,document.body)}
  </>;
}
