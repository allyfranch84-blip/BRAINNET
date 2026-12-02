import React,{useEffect,useState} from 'react';
export default function DocumentReader({observation,kernel,tabId}){
 const [draft,setDraft]=useState(''),[query,setQuery]=useState(''),[section,setSection]=useState(''),[page,setPage]=useState(0);
 const [result,setResult]=useState(null),[error,setError]=useState('');
 const id=observation.observation_id;
 useEffect(()=>{
  let current=true;setResult(null);setError('');
  kernel.call('browser_tab','read_page',tabId,{observation_id:id,query,section,page}).then(r=>{
   if(!current)return;
   if(r?.ok&&r.observation_id===id)setResult(r);else setError(r?.error||'Leitura indisponível.');
  }).catch(()=>{if(current)setError('Ponte de leitura indisponível.');});
  return ()=>{current=false;};
 },[id,tabId,kernel.call,query,section,page]);
 return <section className="bn-document-reader" aria-label="Leitura estruturada">
  <header><strong>{observation.title}</strong><small>{observation.char_count.toLocaleString('pt-BR')} caracteres · {observation.section_count} seções · {observation.block_count} blocos</small></header>
  {observation.truncated&&<small role="status">Limite de extração atingido; o documento pode conter conteúdo adicional.</small>}
  <form onSubmit={e=>{e.preventDefault();setQuery(draft.trim());setPage(0);}}>
   <input value={draft} maxLength={120} placeholder="Buscar no texto observado" aria-label="Buscar no documento" onChange={e=>setDraft(e.target.value)}/>
   <button type="submit">Buscar</button><button type="button" onClick={()=>{setDraft('');setQuery('');setPage(0);}}>Limpar busca</button>
  </form>
  <label>Seção <select value={section} onChange={e=>{setSection(e.target.value);setPage(0);}}>
   <option value="">Todas</option>{(result?.sections|| (section?[section]:[])).map(s=><option key={s}>{s}</option>)}
  </select></label>
  {error?<small role="alert">{error}</small>:!result?<small>Recuperando blocos…</small>:<>
   <div className="bn-document-pages"><button disabled={result.page===0} onClick={()=>setPage(result.page-1)}>Anterior</button><span>{result.matches} blocos · {result.page+1}/{result.pages}</span><button disabled={result.page+1>=result.pages} onClick={()=>setPage(result.page+1)}>Próxima</button></div>
   <div className="bn-document-blocks">{result.blocks.length?result.blocks.map(b=><article key={b.id}><small>#{b.id} · {b.section} · {b.kind}</small>{b.kind==='code'?<pre>{b.text}</pre>:b.kind==='heading'?<strong>{b.text}</strong>:<p>{b.text}</p>}</article>):<p>Nenhum bloco correspondente.</p>}</div>
  </>}
  <small>Leitura parcial do DOM carregado, não verificação factual. Busca local sem LLM.</small>
 </section>;
}
