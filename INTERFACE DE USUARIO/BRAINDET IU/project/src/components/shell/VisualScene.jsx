import React,{useId,useState} from 'react';
import {sceneToSvg} from './sceneExport.mjs';
const palette={blue:'#638ac5',teal:'#0d9488',purple:'#a78bfa',orange:'#d97706',green:'#16a34a',red:'#dc5555',gray:'#8995a5',ink:'currentColor',none:'none'};
export default function VisualScene({data}){
 const id=useId().replace(/:/g,'');
 const color=c=>palette[c];
 const [showSource,setShowSource]=useState(false);
 const [exportMessage,setExportMessage]=useState('');
 function downloadSvg(){
  let url;
  try{
   url=URL.createObjectURL(new Blob([sceneToSvg(data)],{type:'image/svg+xml;charset=utf-8'}));
   const a=document.createElement('a');a.href=url;a.download='brainnet-visual.svg';
   document.body.appendChild(a);try{a.click();}finally{a.remove();}
   setExportMessage('Download solicitado. Se o WebView bloquear, abra Código SVG e copie o conteúdo.');
  }catch{setShowSource(true);setExportMessage('Download indisponível; copie o código SVG abaixo.');}
  finally{if(url)setTimeout(()=>URL.revokeObjectURL(url),30000);}
 }
 return <><svg viewBox="0 0 1000 700" className="bn-visual-svg bn-compositional-scene" role="img" aria-label={data.title}>
 <defs>{Object.keys(palette).filter(c=>c!=='none').map(c=><marker key={c} id={id+c} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill={color(c)}/></marker>)}</defs>
 {data.shapes.map((a,i)=>{
  const [t,x,y,r,b,c,z,last]=a;
  if(t==='rect')return <rect key={i} x={x} y={y} width={r} height={b} rx="12" fill={color(c)} fillOpacity=".16" stroke={color(c)} strokeWidth="3"/>;
  if(t==='ellipse')return <ellipse key={i} cx={x+r/2} cy={y+b/2} rx={r/2} ry={b/2} fill={color(c)} fillOpacity=".22" stroke={color(c)} strokeWidth="3"/>;
  if(t==='line'||t==='arrow')return <line key={i} x1={x} y1={y} x2={r} y2={b} stroke={color(c)} strokeWidth="3.5" strokeLinecap="round" markerEnd={t==='arrow'&&c!=='none'?'url(#'+id+c+')':undefined}/>;
  if(t==='curve')return <path key={i} d={'M'+x+' '+y+' Q'+r+' '+b+' '+c+' '+z} stroke={color(last)} strokeWidth="3" fill="none"/>;
  if(t==='text')return <text key={i} x={x} y={y} fill={color(b)} fontSize={c} textAnchor="middle" dominantBaseline="middle">{r}</text>;
  return null;
 })}
 </svg><small>Ilustração conceitual; não está necessariamente em escala.</small>
 <div className="bn-visual-window-list"><button type="button" onClick={downloadSvg}>Baixar SVG</button><button type="button" aria-pressed={showSource} onClick={()=>setShowSource(v=>!v)}>Código SVG</button></div>
 {exportMessage&&<small role="status">{exportMessage}</small>}
 {showSource&&<textarea aria-label="Código SVG editável em outro programa" readOnly value={sceneToSvg(data)} rows={6} style={{width:'100%',fontFamily:'monospace'}} onFocus={e=>e.target.select()}/>}
 </>;
}
