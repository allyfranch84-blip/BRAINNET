import React,{useRef,useEffect,useState,useMemo} from "react";
import {tokens,sourceLines,boundedLine} from "./editorWorkspace.mjs";
const colors={plain:"#d4d4d4",comment:"#7f9b70",string:"#ce9178",number:"#b5cea8",keyword:"#c586c0",function:"#dcdcaa",type:"#4ec9b0",operator:"#9cdcfe"};
const mono={fontFamily:"Consolas, 'Courier New', monospace",fontSize:13,lineHeight:"21px",tabSize:4,whiteSpace:"pre",fontVariantLigatures:"none",letterSpacing:"normal"};
const renderLine=(s,path)=>tokens(s,path).map(([kind,value],i)=><span key={i} style={{color:colors[kind]}}>{value}</span>);
export function CodeSurface({path,value,first,onChange,disabled,focusLine,changeSpan}){
 const area=useRef(null),layer=useRef(null),gutter=useRef(null);
 const rows=useMemo(()=>value.replace(/\r\n/g,"\n").split("\n"),[value]);
 function scroll(){const a=area.current;if(!a)return;if(layer.current){layer.current.scrollTop=a.scrollTop;layer.current.scrollLeft=a.scrollLeft;}if(gutter.current)gutter.current.scrollTop=a.scrollTop;}
 useEffect(()=>{if(!area.current||!focusLine)return;const a=area.current,idx=focusLine.line-first;if(idx<0||idx>=rows.length)return;const pos=rows.slice(0,idx).reduce((n,l)=>n+l.length+1,0);a.focus();a.setSelectionRange(pos,pos);a.scrollTop=Math.max(0,(idx-3)*21);scroll();},[focusLine,first,path]);
 return <div className="bn-ed-code-surface" style={{display:"flex",flex:"1 1 0",minHeight:90,border:"1px solid #34404b",background:"#101820",borderRadius:8,overflow:"hidden"}}>
 <div ref={gutter} aria-hidden="true" style={{...mono,overflow:"hidden",flex:"0 0 55px",textAlign:"right",padding:"8px 10px 8px 0",color:"#8194a6",background:"#16212b",boxSizing:"border-box"}}>{rows.map((_,i)=><div key={i} style={{color:focusLine?.line===first+i?"#fff":changeSpan&&i>=changeSpan.first&&i<=changeSpan.last?"#80d5ad":undefined,boxShadow:changeSpan&&i>=changeSpan.first&&i<=changeSpan.last?"inset 3px 0 #64c79a":undefined}}>{first+i}</div>)}</div>
 <div style={{flex:1,minWidth:0,position:"relative"}}>
 <pre ref={layer} aria-hidden="true" style={{...mono,position:"absolute",inset:0,margin:0,padding:8,overflow:"hidden",boxSizing:"border-box",pointerEvents:"none"}}>{rows.map((s,i)=><div key={i} style={{height:21,background:focusLine?.line===first+i?"#24394b":changeSpan&&i>=changeSpan.first&&i<=changeSpan.last?"#1b3c31":undefined}}>{renderLine(s,path)}{"\u200b"}</div>)}</pre>
 <textarea ref={area} aria-label="Trecho de código editável" wrap="off" spellCheck={false} disabled={disabled} value={value} onScroll={scroll} onChange={e=>onChange(e.target.value)} style={{...mono,position:"absolute",inset:0,width:"100%",height:"100%",padding:8,margin:0,border:0,outline:"none",resize:"none",boxSizing:"border-box",background:"transparent",color:"transparent",caretColor:"#fff",overflow:"auto"}}/>
 </div></div>;
}
export function ReferencePane({doc,onClose}){
 const [start,setStart]=useState(1),[jump,setJump]=useState("");const rows=useMemo(()=>sourceLines(doc.text),[doc.text]);const last=Math.min(rows.length,start+159);
 return <section className="bn-ed-reference" aria-label="Painel de referência" style={{minWidth:0,overflow:"auto",border:"1px solid #34404b",background:"#101820",color:"#d4d4d4",padding:8}}>
 <header style={{display:"flex",alignItems:"center",gap:5}}><strong style={{overflowWrap:"anywhere",flex:1}}>{doc.path.split("/").at(-1)}</strong><button onClick={onClose}>×</button></header>
 <small>Referência original · somente leitura · {start}–{last} / {rows.length}</small>
 <form onSubmit={e=>{e.preventDefault();const n=boundedLine(jump,rows.length);if(n)setStart(n);}} style={{display:"flex",gap:4,margin:"8px 0"}}><input aria-label="Linha da referência" type="number" min="1" max={rows.length} value={jump} onChange={e=>setJump(e.target.value)} style={{width:75}}/><button>Ir</button><button type="button" disabled={start===1} onClick={()=>setStart(s=>Math.max(1,s-160))}>←</button><button type="button" disabled={last===rows.length} onClick={()=>setStart(last+1)}>→</button></form>
 <div style={{...mono,overflow:"auto"}}>{rows.slice(start-1,last).map((s,i)=><div key={start+i} style={{display:"flex"}}><span style={{display:"inline-block",width:52,flexShrink:0,color:"#8194a6",textAlign:"right",paddingRight:12,userSelect:"none"}}>{start+i}</span><code>{renderLine(s,doc.path)}</code></div>)}</div></section>;
}
