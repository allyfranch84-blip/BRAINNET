import React,{useEffect,useState,useRef} from 'react';
export default function EvaluationHistory({kernel,onClose}){
  const [rounds,setRounds]=useState([]),[selected,setSelected]=useState(null),[turns,setTurns]=useState([]),[error,setError]=useState('');
  const revision=useRef(0);
  useEffect(()=>{
    let alive=true;
    const load=async()=>{
      const rev=++revision.current;
      try{
        const r=await kernel.call('evaluation_history');
        if(!alive||rev!==revision.current)return;
        if(!r?.ok)throw Error(r?.error||'Histórico indisponível');
        setRounds(r.rounds||[]);
        if(selected){
          const s=await kernel.call('evaluation_history',selected.dialogue_id,selected.batch_id);
          if(!alive||rev!==revision.current)return;
          if(!s?.ok)throw Error(s?.error||'Rodada indisponível');
          setTurns(s.turns||[]);
        }
        setError('');
      }catch(e){if(alive&&rev===revision.current)setError(String(e.message||e));}
    };
    load();const timer=setInterval(load,4000);
    return()=>{alive=false;clearInterval(timer);};
  },[kernel.call,selected]);
  const stamp=t=>new Date(t*1000).toLocaleString('pt-BR');
  return <div role="dialog" aria-label="Histórico ChatGPT BRAINNET" style={{position:'fixed',inset:'7vh 5vw',zIndex:9999,display:'flex',flexDirection:'column',gap:12,padding:20,background:'var(--surface, #161b25)',color:'var(--text)',border:'1px solid var(--edge)',borderRadius:18,boxShadow:'0 12px 60px #0009'}}>
    <header style={{display:'flex',justifyContent:'space-between',alignItems:'center'}}><strong>Histórico ChatGPT ↔ BRAINNET</strong><button type="button" onClick={onClose}>Fechar ×</button></header>
    <small>Laboratório de avaliações. Resultados não equivalem a conhecimento factual verificado. Atualização a cada 4 segundos.</small>
    {error&&<p role="alert">{error}</p>}
    <div style={{display:'grid',gridTemplateColumns:'minmax(130px, 30%) minmax(0, 1fr)',gap:12,flex:1,minHeight:0}}>
      <aside style={{overflowY:'auto',borderRight:'1px solid var(--edge)',paddingRight:8}}>
        {!rounds.length&&!error&&<small>Nenhuma rodada registrada.</small>}
        {rounds.map(r=><button type="button" key={r.dialogue_id+':'+r.batch_id} onClick={()=>{setTurns([]);setSelected(r);}} style={{display:'block',textAlign:'left',width:'100%',padding:9,border:'1px solid var(--edge)',borderRadius:8,marginBottom:6,background:selected?.dialogue_id===r.dialogue_id&&selected?.batch_id===r.batch_id?'var(--chip)':'transparent'}}><strong>{r.batch_id?'Rodada de testes':'Diálogo individual'} · {r.total}</strong><small style={{display:'block'}}>{stamp(r.created)}</small><small style={{display:'block',overflowWrap:'anywhere'}}>{r.preview}</small></button>)}
      </aside>
      <section style={{overflowY:'auto',minHeight:0}}>
        {!selected&&<p>Selecione uma rodada à esquerda.</p>}
        {selected&&turns.map((t,i)=><article key={t.trial_id} style={{border:'1px solid var(--edge)',borderRadius:10,padding:12,marginBottom:10,overflowWrap:'anywhere'}}>
          <small>{i+1} · {t.mode} · {t.receipt.status}</small>
          <h4>ChatGPT</h4><p style={{whiteSpace:'pre-wrap'}}>{t.question}</p>
          <h4>BRAINNET</h4><p style={{whiteSpace:'pre-wrap'}}>{t.receipt.reply??(t.receipt.interpretation?JSON.stringify(t.receipt.interpretation,null,2):t.receipt.code||t.receipt.error||t.receipt.status)}</p>
          <small>{Number.isFinite(t.receipt.elapsed_ms)?(t.receipt.elapsed_ms/1000).toFixed(3)+' s · ':''}{Number.isFinite(t.receipt.queue_wait_ms)?'Fila '+(t.receipt.queue_wait_ms/1000).toFixed(3)+' s · ':''}{t.receipt.model||'sem modelo informado'} · {t.receipt.output_tokens??'—'} tokens de saída {t.receipt.truncated?' · resposta truncada':''}</small>
        </article>)}
      </section>
    </div>
  </div>;
}
