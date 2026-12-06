import React,{useState} from 'react';
import {simulate} from './simulationMath.mjs';
import {savedSimulationParams} from './simulationState.mjs';
const fields={
 compound:[['principal','Capital inicial (R$)',0,1000000,100],['rate','Taxa anual (%)',-20,30,.5],['years','Anos',1,40,1]],
 projectile:[['speed','Velocidade (m/s)',1,100,1],['angle','Ângulo (°)',5,85,1],['gravity','Gravidade (m/s²)',1,30,.1]],
 workflow:[['tasks','Tarefas',1,1000,1],['reuse','Reutilização (%)',0,100,1],['tokens','Tokens por tarefa inédita',0,10000,100]]
};
const fmt=x=>Intl.NumberFormat('pt-BR',{maximumFractionDigits:2}).format(x);
export default function Simulation({data,savedState,onSave,saveDisabled=false}){
 const saved=savedSimulationParams(data,savedState);
 const [p,setP]=useState(()=>({...saved||data.params}));
 const [saving,setSaving]=useState(false),[notice,setNotice]=useState("");
 const save=async()=>{if(saving||saveDisabled||!onSave)return;setSaving(true);setNotice("");try{setNotice(await onSave({...p})?"Cenário salvo nesta conversa.":"Salvamento não confirmado.");}catch{setNotice("Salvamento não confirmado.");}finally{setSaving(false);}};
 const result=simulate(data.model,p);
 const all=[...result.points,...(result.baseline||[])],maxX=Math.max(1,...all.map(v=>v.x)),maxY=Math.max(1,...all.map(v=>v.y));
 const point=v=>[48+v.x/maxX*380,156-v.y/maxY*132].join(',');
 return <div className="bn-simulation">
  <small>{data.model==='compound'?'Capitalização anual constante, sem aportes, impostos ou taxas.':data.model==='projectile'?'Movimento ideal sem resistência do ar, partida e chegada na mesma altura.':'Cenário hipotético: tarefas reutilizadas consomem zero tokens, demais têm custo fixo. Não é telemetria.'}</small>
  {fields[data.model].map(([key,label,min,max,step])=><label key={key} className="bn-simulation-field"><span>{label} <strong>{fmt(p[key])}</strong></span><input type="range" min={min} max={max} step={step} value={p[key]} disabled={saving} onChange={e=>{setNotice("");setP(old=>({...old,[key]:Number(e.target.value)}));}}/></label>)}
  <svg viewBox="0 0 450 194" className="bn-visual-svg" role="img" aria-label={result.yLabel+' por '+result.xLabel}>
   <path d="M48 20 V156 H430" stroke="currentColor" fill="none" strokeOpacity=".5"/>
   {[0,.25,.5,.75,1].map((f,i)=><g key={i}><line x1="48" x2="430" y1={156-f*132} y2={156-f*132} stroke="currentColor" strokeOpacity=".12"/><text x="43" y={160-f*132} textAnchor="end" fontSize="9" fill="currentColor">{Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1}).format(f*maxY)}</text></g>)}
   {result.baseline&&<polyline points={result.baseline.map(point).join(' ')} stroke="currentColor" strokeDasharray="5 4" fill="none" strokeWidth="2"/>}
   <polyline points={result.points.map(point).join(' ')} stroke="var(--cyan)" strokeWidth="3" fill="none"/>
   <text x="48" y="169" fontSize="9" fill="currentColor">0</text><text x="430" y="169" fontSize="9" textAnchor="end" fill="currentColor">{fmt(maxX)}</text>
   <text x="240" y="185" fontSize="11" textAnchor="middle" fill="currentColor">{result.xLabel}</text><text x="50" y="12" fontSize="10" fill="currentColor">{result.yLabel}</text>
  </svg>
  <div className="bn-simulation-metrics">{result.metrics.map(([name,v,unit])=><div key={name}><small>{name}</small><strong>{fmt(v)} {unit}</strong></div>)}</div>
  <div className="bn-actions"><button type="button" disabled={saving} onClick={()=>{setP({...data.params});setNotice("");}}>Restaurar parâmetros iniciais</button>{saved&&<button type="button" disabled={saving} onClick={()=>{setP({...saved});setNotice("");}}>Abrir cenário salvo</button>}{onSave&&<button type="button" disabled={saving||saveDisabled} onClick={save}>{saving?"Salvando…":"Salvar cenário na conversa"}</button>}</div><small>O cenário inicial é preservado. Os ajustes só são arquivados quando você salva explicitamente.</small>{notice&&<small role="status">{notice}</small>}
 </div>;
}
