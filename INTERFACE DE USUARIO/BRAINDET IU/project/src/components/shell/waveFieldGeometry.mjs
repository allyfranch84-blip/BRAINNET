export function smoothSamples(input, radius=3) {
 const n=input.length, out=new Float32Array(n);
 for(let i=0;i<n;i++){let sum=0,w=0;for(let k=-radius;k<=radius;k++){const j=Math.max(0,Math.min(n-1,i+k)),weight=radius+1-Math.abs(k);sum+=input[j]*weight;w+=weight;}out[i]=sum/w;}return out;
}

export function interpolate(a,u){const x=Math.max(0,Math.min(1,u))*(a.length-1),i=Math.floor(x),f=x-i;return a[i]*(1-f)+a[Math.min(i+1,a.length-1)]*f;}

export function makeSurface(real,imag,{nx=96,nz=40,part='real',center=0,baseY=0,width=5.5,depth=1.5,smooth=3,gain=1,activity=false,commonScale=1}={}){
 if(!real?.length||real.length!==imag?.length||nx<2||nz<2||nx*nz>65535)throw new Error('Invalid surface');
 const r=smoothSamples(real,smooth),q=smoothSamples(imag,smooth),vertices=new Float32Array(nx*nz*3);
 const scale=activity?Math.max(1,commonScale):Math.max(1,...real.map((v,i)=>Math.hypot(v,imag[i])));
 for(let z=0;z<nz;z++){const v=z/(nz-1),phi=(v-.5)*Math.PI*1.4,profile=.72+.28*Math.cos(phi);
  for(let x=0;x<nx;x++){const u=x/(nx-1),a=interpolate(r,u),b=interpolate(q,u);let value;
   if(activity)value=a*profile/scale;
   else if(part==='amplitude')value=Math.hypot(a,b)*profile/scale;
   else if(part==='phase')value=Math.atan2(b,a)/Math.PI*profile;
   else if(part==='imag')value=(b*Math.cos(phi)+a*Math.sin(phi))/scale;
   else value=(a*Math.cos(phi)-b*Math.sin(phi))/scale;
   const i=(z*nx+x)*3;vertices[i]=(u-.5)*width;vertices[i+1]=baseY+gain*value;vertices[i+2]=center+(v-.5)*depth;
  }
 }
 return vertices;
}

export function makeTopology(nx,nz){
 if(nx<2||nz<2||nx*nz>65535)throw new Error('Invalid topology');
 const faces=[],lines=[];
 for(let z=0;z<nz;z++)for(let x=0;x<nx;x++){const i=z*nx+x;if(x<nx-1)lines.push(i,i+1);if(z<nz-1&&x%8===0)lines.push(i,i+nx);if(x<nx-1&&z<nz-1)faces.push(i,i+nx,i+1,i+1,i+nx,i+nx+1);}
 return {faces:new Uint16Array(faces),lines:new Uint16Array(lines)};
}

export function normals(vertices,nx,nz){
 const result=new Float32Array(vertices.length);
 for(let z=0;z<nz;z++)for(let x=0;x<nx;x++){
  const a=(z*nx+Math.max(0,x-1))*3,b=(z*nx+Math.min(nx-1,x+1))*3,c=(Math.max(0,z-1)*nx+x)*3,d=(Math.min(nz-1,z+1)*nx+x)*3;
  const ux=vertices[b]-vertices[a],uy=vertices[b+1]-vertices[a+1],uz=vertices[b+2]-vertices[a+2],vx=vertices[d]-vertices[c],vy=vertices[d+1]-vertices[c+1],vz=vertices[d+2]-vertices[c+2];
  const i=(z*nx+x)*3,xx=vy*uz-vz*uy,yy=vz*ux-vx*uz,zz=vx*uy-vy*ux,n=Math.hypot(xx,yy,zz)||1;result[i]=xx/n;result[i+1]=yy/n;result[i+2]=zz/n;
 }return result;
}

export function projectPoint(x,y,z,camera,aspect){
 const cy=Math.cos(camera.yaw),sy=Math.sin(camera.yaw),cp=Math.cos(camera.pitch),sp=Math.sin(camera.pitch);
 const px=cy*x-sy*z,pz=sy*x+cy*z,py=cp*y-sp*pz,zz=sp*y+cp*pz,d=8.5-zz,f=3.35*camera.zoom*Math.max(1,aspect/1.65);
 if(d<=0)return null;
 return {x:(1+px*f/aspect/d)*50,y:(1-py*f/d)*50};
}

export function makeDemoTerrain(channels,{nx=96,nz=65,part='real',smooth=3,gain=1.8,width=5.5,depth=3.7}={}){
 if(!channels.length||nx<2||nz<2||nx*nz>65535)throw Error('Invalid demo terrain');
 const profiles=channels.map(c=>{
  const r=smoothSamples(c.real,smooth),q=smoothSamples(c.imag,smooth);
  return {r,q};
 });
 const vertices=new Float32Array(nx*nz*3);
 const value=(p,u)=>{
  const a=interpolate(p.r,u),b=interpolate(p.q,u);
  return part==='imag'?b:part==='amplitude'?Math.hypot(a,b):part==='phase'?Math.atan2(b,a)/Math.PI:a;
 };
 for(let z=0;z<nz;z++){
  const v=z/(nz-1),position=v*(profiles.length-1),i=Math.min(profiles.length-1,Math.floor(position)),j=Math.min(profiles.length-1,i+1),f=position-i,t=f*f*(3-2*f);
  for(let x=0;x<nx;x++){
   const u=x/(nx-1),a=value(profiles[i],u),b=value(profiles[j],u),h=a+(b-a)*t;
   const k=(z*nx+x)*3;vertices[k]=(u-.5)*width;vertices[k+1]=h*gain;vertices[k+2]=(v-.5)*depth;
  }
 }
 return vertices;
}

export function realTerrain(channels,{nx=128,nz=97,gain=.5,commonScale=1,width=5.5,depth=3.7,smoothTime=false}={}){
 if(!channels.length||nx<2||nz<2||nx*nz>65535)throw Error('Invalid activity terrain');
 const out=new Float32Array(nx*nz*3),scale=Math.max(1,commonScale);
 for(let z=0;z<nz;z++){
  const v=z/(nz-1),pos=v*(channels.length-1),i=Math.floor(pos),j=Math.min(i+1,channels.length-1),f=pos-i,t=f*f*(3-2*f);
  for(let x=0;x<nx;x++){
   const u=x/(nx-1),a=interpolateCounts(channels[i].real,u,smoothTime),b=interpolateCounts(channels[j].real,u,smoothTime),k=(z*nx+x)*3;
   out[k]=(u-.5)*width;out[k+1]=gain*(a+(b-a)*t)/scale;out[k+2]=(v-.5)*depth;
  }
 }return out;
}

export function interpolateCounts(values,u,smooth=false){
 if(!values.length)return 0;
 if(!smooth)return values[Math.min(values.length-1,Math.max(0,Math.floor(u*values.length)))];
 const pos=Math.max(0,Math.min(values.length-1,u*values.length-.5)),i=Math.floor(pos),j=Math.min(values.length-1,i+1),f=pos-i,t=f*f*(3-2*f);
 return values[i]+(values[j]-values[i])*t;
}
