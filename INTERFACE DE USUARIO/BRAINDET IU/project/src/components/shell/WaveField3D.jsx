import React,{useEffect,useRef,useState} from 'react';
import {makeSurface,makeTopology,normals,projectPoint,makeDemoTerrain,realTerrain} from './waveFieldGeometry.mjs';

const vertex=`
attribute vec3 position,normal;
uniform float yaw,pitch,distance,aspect,zoom;
uniform vec3 tint;
uniform float wire,terrain,heightScale;
varying vec3 shade;
varying float fog;
void main(){
 float cy=cos(yaw),sy=sin(yaw),cp=cos(pitch),sp=sin(pitch);
 vec3 p=vec3(cy*position.x-sy*position.z,position.y,sy*position.x+cy*position.z);
 p=vec3(p.x,cp*p.y-sp*p.z,sp*p.y+cp*p.z);
 float d=distance-p.z;
 float f=3.35*zoom*max(1.0,aspect/1.65);
 gl_Position=vec4(p.x*f/aspect,p.y*f,1.04*d-0.65,d);
 vec3 n=normalize(normal);
 float diffuse=max(0.0,dot(n,normalize(vec3(-0.45,0.82,0.56))));
 float rim=pow(1.0-abs(n.y),2.0);
 float h=clamp(terrain>1.5?position.y/max(heightScale,0.01):0.5+position.y/(2.0*max(heightScale,0.01)),0.0,1.0);
 vec3 relief=mix(vec3(0.08,0.25,0.58),vec3(0.14,0.74,0.55),smoothstep(0.0,0.48,h));
 relief=mix(relief,vec3(0.94,0.77,0.26),smoothstep(0.45,0.76,h));
 relief=mix(relief,vec3(0.92,0.30,0.18),smoothstep(0.74,1.0,h));
 vec3 base=mix(tint,relief,step(0.5,terrain));
 shade=mix(base*(0.38+0.65*diffuse),vec3(1.0,0.96,0.94),0.19*diffuse+0.25*rim);
 shade=mix(shade,vec3(0.94,0.96,1.0),wire*0.65);
 fog=clamp(1.23-d*0.045,0.35,1.0);
}`;
const fragment=`
precision mediump float;
uniform float opacity,points;
varying vec3 shade;
varying float fog;
void main(){
 if(points>0.5 && length(gl_PointCoord-0.5)>0.5)discard;
 gl_FragColor=vec4(mix(vec3(0.025,0.037,0.075),shade,fog),opacity);
}`;
// WebGL point size is set explicitly for the point-cloud style.
const vertexSource=vertex.replace('float d=distance-p.z;','gl_PointSize=1.65; float d=distance-p.z;');
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function rgb(s){return [1,3,5].map(i=>parseInt(s.slice(i,i+2),16)/255);}
function programFor(gl){
 const shaders=[];
 try{
  for(const [kind,src] of [[gl.VERTEX_SHADER,vertexSource],[gl.FRAGMENT_SHADER,fragment]]){
   const shader=gl.createShader(kind);if(!shader)throw Error('Shader indisponível');shaders.push(shader);gl.shaderSource(shader,src);gl.compileShader(shader);
   if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader)||'Shader inválido');
  }
  const program=gl.createProgram();if(!program)throw Error('Programa indisponível');
  shaders.forEach(s=>gl.attachShader(program,s));gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS)){gl.deleteProgram(program);throw Error('Link WebGL indisponível');}
  return program;
 }finally{shaders.forEach(s=>gl.deleteShader(s));}
}
const initialCamera=()=>({yaw:-.27,pitch:.56,zoom:1});
export default function WaveField3D({channels,mode,scope,group,selected,part,paused,lite,style,quality,autoOrbit,speed,smoothing,gain,demoChannels,colors,surfaceOpacity,wireOpacity,domain,showPeaks,smoothTime,onPeak,onFallback}){
 const canvas=useRef(null),camera=useRef(initialCamera()),drag=useRef(null),state=useRef({}),[failure,setFailure]=useState(''),[markers,setMarkers]=useState([]);
 state.current={channels,mode,scope,group,selected,part,paused,lite,style,quality,autoOrbit,speed,smoothing,gain,demoChannels,colors,surfaceOpacity,wireOpacity,domain,showPeaks,smoothTime};
 useEffect(()=>{
  const el=canvas.current;let gl,program,raf,ro;const buffers=new Map();let topology=null;let stopped=false;let lost=false;
  const fail=()=>{stopped=true;cancelAnimationFrame(raf);setMarkers([]);setFailure('WebGL indisponível ou contexto perdido. Selecione 2D para continuar.');};
  const onLost=e=>{e.preventDefault();lost=true;fail();};
  const onWheel=e=>{e.preventDefault();camera.current.zoom=clamp(camera.current.zoom*Math.exp(-e.deltaY*.001),.55,1.7);};
  const reduce=window.matchMedia('(prefers-reduced-motion: reduce)');
  function clean(){
   stopped=true;cancelAnimationFrame(raf);ro?.disconnect();el.removeEventListener('webglcontextlost',onLost);el.removeEventListener('wheel',onWheel);
   if(gl&&!lost){for(const b of buffers.values()){gl.deleteBuffer(b.buffer);gl.deleteBuffer(b.normal);}if(topology){gl.deleteBuffer(topology.faces);gl.deleteBuffer(topology.lines);}if(program)gl.deleteProgram(program);}
  }
  try{
   gl=el.getContext('webgl',{alpha:false,antialias:true,depth:true,powerPreference:'low-power'});
   if(!gl)throw Error('WebGL indisponível');
   program=programFor(gl);gl.useProgram(program);
   const position=gl.getAttribLocation(program,'position'),normal=gl.getAttribLocation(program,'normal');gl.enableVertexAttribArray(position);gl.enableVertexAttribArray(normal);
   const uniform={};for(const name of ['yaw','pitch','distance','aspect','zoom','tint','opacity','points','wire','terrain','heightScale'])uniform[name]=gl.getUniformLocation(program,name);
   gl.enable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.clearColor(.025,.037,.075,1);
   function resize(){
    const c=state.current,dpr=Math.min(window.devicePixelRatio||1,c.lite||c.quality==='low'?1:1.5);
    const w=Math.max(1,Math.round(el.clientWidth*dpr)),h=Math.max(1,Math.round(el.clientHeight*dpr));
    if(el.width!==w||el.height!==h){el.width=w;el.height=h;}gl.viewport(0,0,w,h);
   }
   ro=new ResizeObserver(resize);ro.observe(el);resize();
   el.addEventListener('webglcontextlost',onLost);el.addEventListener('wheel',onWheel,{passive:false});
   let last=0,elapsed=0,lastMarkers=0;
   function draw(ts){
    if(stopped)return;raf=requestAnimationFrame(safeDraw);
    const c=state.current;const low=c.lite||c.quality==='low';const interval=low?66:33;
    if(ts-last<interval)return;const dt=last?Math.min(.1,(ts-last)/1000):0;last=ts;
    if(!c.paused&&!reduce.matches){elapsed+=dt*c.speed;if(c.autoOrbit&&!drag.current)camera.current.yaw+=dt*.095*c.speed;}
    const realJoined=c.mode==='observed'&&c.domain==='activity'&&c.scope==='terrain';
    const fhrrJoined=c.mode==='observed'&&(c.domain==='fhrr'&&c.scope==='terrain'||c.domain==='active'&&c.scope!=='overlay');
    const joined=realJoined||fhrrJoined||(c.mode==='demo'&&(c.scope==='all'||c.scope==='overlay'||c.scope==='terrain'));
    const nx=low?56:c.quality==='high'?128:96,nz=joined?(low?33:c.quality==='high'?97:65):(low?18:c.quality==='high'?64:40);
    if(!topology||topology.nx!==nx||topology.nz!==nz){
     if(topology){gl.deleteBuffer(topology.faces);gl.deleteBuffer(topology.lines);}
     const t=makeTopology(nx,nz),faces=gl.createBuffer(),lines=gl.createBuffer();
     gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,faces);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,t.faces,gl.STATIC_DRAW);
     gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,lines);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,t.lines,gl.STATIC_DRAW);
     topology={nx,nz,faces,lines,faceCount:t.faces.length,lineCount:t.lines.length};
    }
    resize();let list=c.mode==='demo'?c.demoChannels(elapsed):c.channels;
    if(c.scope==='group')list=list.filter(v=>v.group===c.group);
    if(c.scope==='single')list=list.filter(v=>v.id===c.selected);
    list=[...list].sort((a,b)=>a.group.localeCompare(b.group)||a.id.localeCompare(b.id));
    if(joined&&list.length)list=[{id:realJoined?'real_terrain':fhrrJoined?'fhrr_terrain':'demo_terrain',group:'terrain',sequence:0,profiles:list}];
    const count=list.length,overlay=c.scope==='overlay',spacing=count>1?Math.min(.85,3/count):0,active=new Set();
    const activity=c.mode==='observed'&&c.domain==='activity',commonScale=activity?Math.max(1,...c.channels.flatMap(v=>v.real)):1;
    const objects=list.map((v,j)=>{
     active.add(v.id);let entry=buffers.get(v.id);
     if(!entry){entry={buffer:gl.createBuffer(),normal:gl.createBuffer(),values:null};buffers.set(v.id,entry);}
     const center=overlay?0:(j-(count-1)/2)*spacing;
     const baseY=overlay?(j-(count-1)/2)*.25:0;
     const key=[c.mode,c.domain,v.sequence,nx,nz,c.part,center,baseY,c.smoothing,c.gain,overlay,count,commonScale,c.smoothTime,realJoined?v.profiles.map(p=>p.id+':'+p.real.join(',')).join(';'):fhrrJoined?v.profiles.map(p=>p.id+':'+(p.revision??p.sequence)).join(';'):activity?v.real.join(','):''].join(':');
     // Sample changes drive interpolation; the measured source is not animated synthetically.
     if(entry.key!==key||c.mode==='demo'){
      entry.target=realJoined?realTerrain(v.profiles,{nx,nz,gain:c.gain,commonScale,smoothTime:c.smoothTime}):joined?makeDemoTerrain(v.profiles,{nx,nz,part:c.part,smooth:c.smoothing,gain:c.gain}):makeSurface(v.real,v.imag,{nx,nz,part:c.part,center,baseY,depth:count===1?3.1:overlay?2.6:Math.max(.18,spacing*.88),smooth:activity?0:c.smoothing,gain:c.gain,activity,commonScale});
      entry.key=key;if(!entry.values||entry.values.length!==entry.target.length||entry.mode!==c.mode||c.mode==='demo'||realJoined||fhrrJoined||reduce.matches){entry.values=entry.target.slice();}entry.mode=c.mode;entry.dirty=true;
     }
     if(entry.dirty){
      let delta=0;const a=c.paused||reduce.matches?1:Math.min(1,dt*9);
      for(let i=0;i<entry.values.length;i++){const d=entry.target[i]-entry.values[i];entry.values[i]+=d*a;delta=Math.max(delta,Math.abs(d));}
      gl.bindBuffer(gl.ARRAY_BUFFER,entry.buffer);gl.bufferData(gl.ARRAY_BUFFER,entry.values,gl.DYNAMIC_DRAW);gl.bindBuffer(gl.ARRAY_BUFFER,entry.normal);gl.bufferData(gl.ARRAY_BUFFER,normals(entry.values,nx,nz),gl.DYNAMIC_DRAW);entry.dirty=delta>.001;
     }
     return {entry,color:joined?[0.4,0.6,0.5]:rgb(c.colors[v.id]),center,channel:v,terrain:realJoined?2:joined?1:0};
    });
    for(const [id,b] of buffers)if(!active.has(id)){gl.deleteBuffer(b.buffer);gl.deleteBuffer(b.normal);buffers.delete(id);}
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);const cam=camera.current;
    gl.uniform1f(uniform.yaw,cam.yaw);gl.uniform1f(uniform.pitch,cam.pitch);gl.uniform1f(uniform.distance,8.5);gl.uniform1f(uniform.aspect,Math.max(.65,el.width/el.height));gl.uniform1f(uniform.zoom,cam.zoom);
    objects.sort((a,b)=>(a.center-b.center)*Math.cos(cam.yaw));
    const bind=o=>{gl.bindBuffer(gl.ARRAY_BUFFER,o.entry.buffer);gl.vertexAttribPointer(position,3,gl.FLOAT,false,0,0);gl.bindBuffer(gl.ARRAY_BUFFER,o.entry.normal);gl.vertexAttribPointer(normal,3,gl.FLOAT,false,0,0);gl.uniform3fv(uniform.tint,o.color);gl.uniform1f(uniform.terrain,o.terrain);gl.uniform1f(uniform.heightScale,c.gain);};
    // Polygon surface is primary. Lines are only an independent optional overlay.
    gl.uniform1f(uniform.wire,0);gl.uniform1f(uniform.points,0);
    gl.depthMask(joined||c.surfaceOpacity>=.98);gl.uniform1f(uniform.opacity,c.surfaceOpacity);
    gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,topology.faces);
    for(const o of objects){bind(o);gl.drawElements(gl.TRIANGLES,topology.faceCount,gl.UNSIGNED_SHORT,0);}
    gl.disable(gl.POLYGON_OFFSET_FILL);gl.depthMask(true);
    if(c.wireOpacity>0){
     gl.depthMask(false);gl.uniform1f(uniform.wire,1);gl.uniform1f(uniform.opacity,c.wireOpacity);
     gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,topology.lines);
     for(const o of objects){bind(o);gl.drawElements(gl.LINES,topology.lineCount,gl.UNSIGNED_SHORT,0);}
     gl.depthMask(true);
    }
    if(ts-lastMarkers>100){
     lastMarkers=ts;const next=[];
     if(activity&&c.showPeaks){for(const o of objects){const rows=realJoined?o.channel.profiles:[o.channel];for(const [row,v] of rows.entries())for(const peak of (v.peaks||[]).slice(0,!realJoined&&count===1?12:1)){
      const z=realJoined?Math.round((rows.length===1?.5:row/(rows.length-1))*(nz-1)):Math.floor(nz/2);
      const u=realJoined?(peak.index+.5)/v.real.length:peak.index/(v.real.length-1||1);
      const i=(z*nx+Math.round(u*(nx-1)))*3;
      const a=o.entry.values,pt=projectPoint(a[i],a[i+1],a[i+2],cam,Math.max(.65,el.width/el.height));
      if(pt&&pt.x>=3&&pt.x<=97&&pt.y>=8&&pt.y<=91)next.push({...pt,id:v.id,label:v.label,peak,color:c.colors[v.id]});
     }}}
     setMarkers(prev=>prev.length||next.length?next:prev);
    }
   }
   function safeDraw(ts){try{draw(ts);}catch{fail();}}
   raf=requestAnimationFrame(safeDraw);
  }catch{fail();}
  return clean;
 },[]);
 const move=e=>{if(!drag.current)return;const dx=e.clientX-drag.current.x,dy=e.clientY-drag.current.y;camera.current.yaw+=dx*.006;camera.current.pitch=clamp(camera.current.pitch+dy*.005,-1.25,1.25);drag.current={x:e.clientX,y:e.clientY};};
 return <div className="bn-wave-field3d"><canvas ref={canvas} aria-label="Superfícies de fasores em espaço tridimensional" tabIndex={0} onPointerDown={e=>{drag.current={x:e.clientX,y:e.clientY};e.currentTarget.setPointerCapture(e.pointerId);}} onPointerMove={move} onPointerUp={()=>drag.current=null} onPointerCancel={()=>drag.current=null} onLostPointerCapture={()=>drag.current=null} onKeyDown={e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','Home'].includes(e.key)){e.preventDefault();if(e.key==='Home')camera.current=initialCamera();else if(e.key==='ArrowLeft')camera.current.yaw-=.1;else if(e.key==='ArrowRight')camera.current.yaw+=.1;else if(e.key==='ArrowUp')camera.current.pitch=clamp(camera.current.pitch-.1,-1.25,1.25);else if(e.key==='ArrowDown')camera.current.pitch=clamp(camera.current.pitch+.1,-1.25,1.25);else camera.current.zoom=clamp(camera.current.zoom*(e.key==='+'?1.1:.9),.55,1.7);}}}/>
 {!failure&&markers.map(m=><button key={m.id+':'+m.peak.index} className="bn-wave-peak-marker" style={{left:m.x+'%',top:m.y+'%',borderColor:m.color}} title={m.label+' · '+m.peak.value+' evento(s)'} aria-label={m.label+' · '+m.peak.value+' evento(s)'} onClick={()=>onPeak(m)}><i style={{background:m.color}}/>{m.peak.value}</button>)}
 {failure?<div className="bn-wave-empty"><p role="status">{failure}</p><button onClick={onFallback}>Abrir 2D analítico</button></div>:<div className="bn-wave-camera"><span>Arraste para orbitar · roda para zoom</span><button onClick={()=>{camera.current=initialCamera();}}>Centralizar</button></div>}
 </div>;
}
