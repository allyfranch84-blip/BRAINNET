import React,{useState,useRef} from "react";
import {resizePair} from "./editorLayout.mjs";
export function ResizeHandle({axis="x",label,onStart,onDelta}){
 const drag=useRef(null);
 const coordinate=e=>axis==="x"?e.clientX:e.clientY;
 return <div className="bn-ide-handle" data-axis={axis} role="separator" aria-label={label} aria-orientation={axis==="x"?"vertical":"horizontal"} tabIndex={0}
 onPointerDown={e=>{if(e.button!==0)return;e.preventDefault();e.currentTarget.setPointerCapture(e.pointerId);drag.current={at:coordinate(e),apply:onStart()};}}
 onPointerMove={e=>{if(drag.current)drag.current.apply(coordinate(e)-drag.current.at);}}
 onPointerUp={()=>{drag.current=null;}} onPointerCancel={()=>{drag.current=null;}} onLostPointerCapture={()=>{drag.current=null;}}
 onKeyDown={e=>{const keys=axis==="x"?["ArrowLeft","ArrowRight"]:["ArrowUp","ArrowDown"];if(keys.includes(e.key)){e.preventDefault();onDelta(e.key===keys[0]?-16:16);}}}/>;
}
export function SplitStrip({items,axis="x",label="Redimensionar painel"}){
 const host=useRef(null),[saved,setSaved]=useState({key:"",weights:[]});
 const visible=items.filter(item=>item.visible!==false);
 const key=visible.map(item=>item.id).join("|");
 const weights=saved.key===key?saved.weights:visible.map(()=>100/visible.length);
 const size=()=>Math.max(1,axis==="x"?host.current?.clientWidth||1:host.current?.clientHeight||1);
 function move(i,base,span,delta){setSaved({key,weights:resizePair(base,i,100*delta/span)});}
 return <div className="bn-ide-strip" data-axis={axis} ref={host}>{items.map(item=>{const i=visible.findIndex(v=>v.id===item.id);return <React.Fragment key={item.id}>
 {i>0&&<ResizeHandle axis={axis} label={label+" "+i} onStart={()=>{const base=weights.slice(),span=size();return delta=>move(i-1,base,span,delta);}} onDelta={delta=>move(i-1,weights,size(),delta)}/>}
 <div className="bn-ide-strip-item" hidden={i<0} style={{flexGrow:weights[i]??0}}>{item.content}</div>
 </React.Fragment>;})}</div>;
}
