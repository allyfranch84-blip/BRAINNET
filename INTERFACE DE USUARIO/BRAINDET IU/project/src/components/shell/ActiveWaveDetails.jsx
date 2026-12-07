import React from 'react';
const names={situation:'Memória situacional',hmem:'HMEM',interface:'Interface',vision:'Visão',reasoning:'Raciocínio'};
const fmt=(n,d=3)=>Number.isFinite(n)?n.toFixed(d):'—';
export default function ActiveWaveDetails({snapshot}){
 const a=snapshot?.active,t=snapshot?.attention,s=snapshot?.scoped_projection,r=snapshot?.shadow_recall;
 if(!a)return <p>Campo ativo indisponível neste Kernel.</p>;
 return <div className="bn-wave-channels">
  <article><b>Campo global · {a.status}</b><span>RMS adimensional: {fmt(a.field?.rms)} · meia-vida {a.half_life_s} s · expiração {a.ttl_s} s</span><small>Campo global por operação, não isolado por tarefa. Sem frequência física medida.</small></article>
  {(a.channels||[]).map(c=><article key={c.operation}><b>{c.operation}</b><span>Ativação: {fmt(c.activation*100,1)}% · RMS: {fmt(c.rms)}</span><small>{fmt(c.age_ms,0)} ms na leitura</small></article>)}
  <article><b>Correlação entre operações</b>{(a.associations||[]).map(p=><small key={p.a+':'+p.b}>{p.a} × {p.b} · {fmt(p.cosine)}</small>)}{!a.associations?.length&&<small>Sem pares ativos.</small>}</article>
  <article><b>Produtores · última tarefa retida</b><small>Seleção por recência, não necessariamente a tarefa em foco.</small>{(s?.producers||[]).map(p=><span key={p.producer}>{names[p.producer]||p.producer} · RMS {fmt(p.rms)}</span>)}{!s?.producers?.length&&<small>Sem contexto atribuído.</small>}</article>
  <article><b>Componentes harmônicos espaciais</b>{(s?.harmonics||[]).map(h=><span key={h.mode}>Modo {h.mode} · fração de energia {h.energy_fraction===null?'indefinida':fmt(h.energy_fraction*100,1)+'%'}</span>)}{s?.compression?<small>Um modo: {fmt(s.compression.mean_cosine)} cosseno médio · erro relativo {fmt(s.compression.relative_error)}</small>:<small>Necessários dois ou mais produtores da mesma tarefa.</small>}</article>
  <article><b>Atenção seletiva · última avaliação em sombra</b><small>Recibo histórico; não representa atenção atual nem altera decisões.</small>{Object.entries(t?.latest?.gates||{}).map(([k,g])=><span key={k}>{names[k]||k} · gate {fmt(g.gate)} · alinhamento {fmt(g.alignment)}</span>)}<small>Avaliações: {t?.counts?.evaluated??0} · mudanças de primeiro colocado: {t?.counts?.changed??0} · referências de identidade: {t?.counts?.reference_cases??0}</small><small>Recuperação contextual uniforme: {r?.counts?.evaluated??0} comparações.</small></article>
 </div>;
}
