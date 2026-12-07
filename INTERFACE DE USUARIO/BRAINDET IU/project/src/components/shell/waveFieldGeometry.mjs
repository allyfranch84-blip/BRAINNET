export function smoothSamples(input, radius=3) {
 const n=input.length, out=new Float32Array(n);
 for(let i=0;i<n;i++){let sum=0,w=0;for(let k=-radius;k<=radius;k++){const j=Math.max(0,Math.min(n-1,i+k)),weight=radius+1-Math.abs(k);sum+=input[j]*weight;w+=weight;}out[i]=sum/w;}return out;
}

export function interpolate(a,u){const x=Math.max(0,Math.min(1,u))*(a.length-1),i=Math.floor(x),f=x-i;return a[i]*(1-f)+a[Math.min(i+1,a.length-1)]*f;}

export function makeSurface(real,imag,{nx=96,nz=40,part='real',center=0,baseY=0,width=5.5,depth=1.5,smooth=3,gain=1}={}){
 if(!real?.length||real.length!==imag?.length||nx<2||nz<2||nx*nz>65535)throw new Error('Invalid surface');
 const r=smoothSamples(real,smooth),q=smoothSamples(imag,smooth),vertices=new Float32Array(nx*nz*3);
 const scale=Math.max(1,...real.map((v,i)=>Math.hypot(v,imag[i])));
 for(let z=0;z<nz;z++){const v=z/(nz-1),phi=(v-.5)*Math.PI*1.4,profile=.72+.28*Math.cos(phi);
  for(let x=0;x<nx;x++){const u=x/(nx-1),a=interpolate(r,u),b=interpolate(q,u);let value;
   if(part==='amplitude')value=Math.hypot(a,b)*profile/scale;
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
