export const DEFAULTS={"projection":"3d","part":"real","surfaceOpacity":0.95,"wireOpacity":0.15,"quality":"high","smoothing":8,"gain":0.5,"speed":1,"autoOrbit":false};
export function valuesFor(channel,kind,part){
 if(kind==='signals')return channel.points.map(p=>p.value* (channel.unit==='%'?100:1));
 if(kind==='activity')return channel.real.map((v,i)=>i<(channel.firstBin??0)?null:v);
 return channel.real.map((r,i)=>part==='imag'?channel.imag[i]:part==='amplitude'?Math.hypot(r,channel.imag[i]):part==='phase'?Math.atan2(channel.imag[i],r):r);
}

export function axisFor(kind,part,values,{fixed=false,fixedMax=5,signal}={}){
 if(kind==='signals')return {min:0,max:signal.unit==='%'?100:signal.max,unit:signal.unit==='%'?'%':signal.unit==='/255'?'nível de cinza':'FS'};
 if(kind==='activity')return {min:0,max:fixed?Math.max(1,Math.floor(fixedMax)):Math.max(1,Math.ceil(Math.max(0,...values.filter(Number.isFinite)))),unit:'eventos / 500 ms'};
 if(part==='phase')return {min:-Math.PI,max:Math.PI,unit:'rad'};
 const m=fixed?1:Math.max(1,...values.filter(Number.isFinite).map(Math.abs));
 return {min:part==='amplitude'?0:-m,max:m,unit:kind==='demo'?'valor simulado (adimensional)':part==='amplitude'?'magnitude (adimensional)':'componente '+(part==='imag'?'imaginária':'real')+' (adimensional)'};
}

export function ticksFor(axis,kind){
 if(kind==='activity'){const step=Math.max(1,Math.ceil(axis.max/4));const t=[];for(let i=0;i<=axis.max;i+=step)t.push(i);if(t[t.length-1]!==axis.max)t.push(axis.max);return t;}
 return Array.from({length:5},(_,i)=>axis.min+(axis.max-axis.min)*i/4);
}

export function stepSegments(values){
 return values.flatMap((v,i)=>Number.isFinite(v)?[{from:i/values.length,to:(i+1)/values.length,value:v}]:[]);
}
