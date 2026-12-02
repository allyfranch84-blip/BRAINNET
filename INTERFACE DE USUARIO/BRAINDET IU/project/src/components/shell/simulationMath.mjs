// Deterministic simulation math; no eval or generated code.
export function simulate(model,p){
 if(model==='compound'){
   const points=Array.from({length:p.years+1},(_,i)=>({x:i,y:p.principal*(1+p.rate/100)**i}));
   return {points,metrics:[['Saldo final',points.at(-1).y,'R$'],['Variação',points.at(-1).y-p.principal,'R$']],xLabel:'Anos',yLabel:'Saldo (R$)'};
 }
 if(model==='projectile'){
   const a=p.angle*Math.PI/180, vx=p.speed*Math.cos(a),vy=p.speed*Math.sin(a),t=2*vy/p.gravity;
   const points=Array.from({length:41},(_,i)=>{const ti=t*i/40;return {x:vx*ti,y:Math.max(0,vy*ti-p.gravity*ti*ti/2)}});
   return {points,metrics:[['Alcance',vx*t,'m'],['Altura máxima',vy*vy/(2*p.gravity),'m'],['Tempo',t,'s']],xLabel:'Distância (m)',yLabel:'Altura (m)'};
 }
 const baseline=p.tasks*p.tokens,estimated=baseline*(1-p.reuse/100);
 return {points:[{x:0,y:0},{x:p.tasks,y:estimated}],metrics:[['Sem reutilização',baseline,'tokens'],['Estimativa com reutilização',estimated,'tokens'],['Economia estimada',baseline-estimated,'tokens']],xLabel:'Tarefas',yLabel:'Tokens estimados',baseline:[{x:0,y:0},{x:p.tasks,y:baseline}]};
}
