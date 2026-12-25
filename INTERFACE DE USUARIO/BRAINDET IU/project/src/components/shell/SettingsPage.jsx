import React, {useEffect,useState} from "react";
import {GLASS_OPTIONS} from "./useShellSettings";
import ThemePicker from "./ThemePicker";
import RemoteChatLauncher from "./RemoteChatLauncher";
export default function SettingsPage({theme,onToggleTheme,browserPreference,onBrowserPreference,browserPreferenceError,autoMemory,onAutoMemory,lite,onLite,glass,onGlass,showPointers,onShowPointers,onHotbar,kernel,homeLayout,onBack}){
 const apiSlots=[["openrouter","OpenRouter · padrão opcional"],["openrouter_super","Nemotron 3.5 Super VL · chave individual"],["openrouter_ultra","Nemotron 3 Ultra · chave individual"],["openrouter_decider","Perplexity Decider V1.3 · chave individual"]];
 const [apiKeyState,setApiKeyState]=useState({});
 const [apiKeyBusy,setApiKeyBusy]=useState(false);
 const [apiKeyNotice,setApiKeyNotice]=useState("");
 useEffect(()=>{let live=true;Promise.all(["openrouter","openrouter_super","openrouter_ultra","openrouter_decider"].map(async id=>[id,await kernel.call("api_key_settings","status",id)])).then(rows=>{
  if(live)setApiKeyState(Object.fromEntries(rows.filter(([,r])=>r?.ok)));
 }).catch(()=>{});return()=>{live=false;};},[kernel.call]);
 async function apiKeyAction(action,id){
  setApiKeyBusy(true);setApiKeyNotice("");
  try{
   // Only action/provider cross WebView. Password input stays in the
   // native Windows dialog, never in React, chat or a bridge argument.
   const r=await kernel.call("api_key_settings",action,id);
   if(!r?.ok){setApiKeyNotice("Não confirmei a operação no cofre do Windows ("+(r?.status||"indisponível")+").");return;}
   setApiKeyState(previous=>({...previous,[id]:r}));
   setApiKeyNotice(r.status==="SAVED"?"Chave individual salva no Gerenciador de Credenciais. Validade ainda não testada."
    :r.status==="REMOVED"?"Chave local removida.":r.status==="CANCELLED"?"Operação cancelada.":"Configuração consultada.");
  }catch{setApiKeyNotice("Cofre local indisponível.");}finally{setApiKeyBusy(false);}
 }
 const [reviewPrefs,setReviewPrefs]=useState(null);
 const [reviewBusy,setReviewBusy]=useState(false);
 const [reviewResult,setReviewResult]=useState(null);
 const [reviewError,setReviewError]=useState("");
 useEffect(()=>{let live=true;kernel.call("workspace_memory_restructure_settings").then(r=>{
  if(live&&r?.ok)setReviewPrefs({mode:r.mode,level:r.level});
 }).catch(()=>{if(live)setReviewError("Controle de revisão indisponível.");});return()=>{live=false;};},[kernel.call]);
 async function saveReview(mode,level){
  setReviewBusy(true);setReviewError("");setReviewResult(null);
  try{const r=await kernel.call("workspace_memory_restructure_settings",mode,level);
   if(!r?.ok||r.mode!==mode||r.level!==level)throw Error(r?.error||"Preferência não confirmada.");
   setReviewPrefs({mode:r.mode,level:r.level});
  }catch(e){setReviewError(String(e.message||e));}finally{setReviewBusy(false);}
 }
 async function runReview(){
  setReviewBusy(true);setReviewError("");setReviewResult(null);
  try{const r=await kernel.call("workspace_memory_restructure");
   if(!r?.ok||r.schema!=="memory.restructure.v1")throw Error(r?.error||"Revisão indisponível.");
   // Retain display-only candidate labels, not source IDs/excerpts.
   setReviewResult({status:r.status,units:r.units,pairs:r.pairs_examined,count:r.candidate_count,
    partial:r.partial_pairs,ms:r.elapsed_ms,proposals:(r.proposals||[]).map(p=>({
     concepts:p.concepts,correspondences:p.correspondences.map(m=>({predicate:m.predicate,
     left:m.left_neighbor,right:m.right_neighbor,direction:m.direction}))}))});
  }catch(e){setReviewError(String(e.message||e));}finally{setReviewBusy(false);}
 }
 const reviewStates={PREVIEW_READY:"Propostas disponíveis",NO_SUPPORTED_PATTERN:"Nenhuma analogia sustentada nesta revisão",NO_EVIDENCE:"Sem relações elegíveis no chat ativo",WINDOW_LIMIT:"Janela excedida; revisão não concluída",TIME_LIMIT:"Orçamento de tempo atingido",DEFERRED:"Adiada por orçamento, carga ou outra tarefa",DISABLED:"Desativada",UNAVAILABLE:"Indisponível",SCOPE_REJECTED:"Escopo alterado ou indisponível",PREFERENCE_CHANGED:"Preferência alterada",CANCELLED:"Cancelada",UNSUPPORTED_RELATION_FORMAT:"Formato de relação incompatível"};
 const card={border:"1px solid var(--edge)",borderRadius:16,padding:18,display:"flex",flexDirection:"column",gap:14};
 const line={display:"flex",alignItems:"center",justifyContent:"space-between",gap:14,flexWrap:"wrap"};
 return <div style={{height:"100%",overflowY:"auto",padding:12,display:"flex",flexDirection:"column",gap:16}}>
  <header style={line}><div><h1 style={{fontSize:34,fontWeight:300}}>Configurações</h1><p style={{opacity:.7}}>Preferências e conexões da BRAINNET</p></div><button className="bn-field" onClick={onBack}>Voltar ao início</button></header>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>Aparência e desempenho</h2>
   <label style={line}>Tema <ThemePicker theme={theme} onToggle={onToggleTheme}/></label>
   <label style={line}><span>Modo leve<small style={{display:"block",opacity:.7}}>Reduz animações e desativa o desfoque</small></span><input type="checkbox" checked={lite} onChange={e=>onLite(e.target.checked)}/></label>
   <fieldset className="bn-glass-options">
    <legend>Efeitos de transparência</legend>
    <small>Escolha cada efeito separadamente, inclusive no modo leve. Os painéis incluem Notas e Configurações.</small>
    {GLASS_OPTIONS.map(([key,label]) => (
     <label key={key}>{label}
      <input type="checkbox" checked={glass.includes(key)} onChange={e=>{
       const enabled=e.target.checked;
       onGlass(previous=>enabled ? [...previous,key] : previous.filter(item=>item!==key));
      }}/>
     </label>
    ))}
   </fieldset>
   <label style={line}>Indicadores de ações <input type="checkbox" checked={showPointers} onChange={e=>onShowPointers(e.target.checked)}/></label>
   <div style={line}><span>Hotbar</span><button className="bn-field" disabled={kernel.bridge!=="pywebview"} onClick={onHotbar}>Abrir Hotbar</button></div>
  </section>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>Cognição e navegação</h2>
   <label style={line}><span>Memória seletiva automática<small style={{display:"block",opacity:.7}}>Registra preferências e objetivos explícitos como notas locais.</small></span><input type="checkbox" checked={autoMemory} onChange={e=>onAutoMemory(e.target.checked)}/></label>
   <label style={line}>Navegador padrão <select className="bn-field" value={browserPreference} onChange={e=>onBrowserPreference(e.target.value)}><option value="ask">Perguntar</option><option value="internal">Interno por padrão</option></select></label>
   {browserPreferenceError&&<p role="alert">{browserPreferenceError}</p>}
  </section>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>Reestruturação da memória</h2>
   <p style={{opacity:.8}}>Prévia não destrutiva de analogias entre relações armazenadas no H-MEM do chat ativo. Não altera fatos nem apaga memórias.</p>
   <label style={line}>Modo <select className="bn-field" disabled={!reviewPrefs||reviewBusy} value={reviewPrefs?.mode||"off"} onChange={e=>saveReview(e.target.value,reviewPrefs.level)}><option value="off">Desativada</option><option value="manual">Manual</option><option value="auto">Automática após aquisição</option></select></label>
   <label style={line}>Orçamento <select className="bn-field" disabled={!reviewPrefs||reviewBusy} value={reviewPrefs?.level||"reduced"} onChange={e=>saveReview(reviewPrefs.mode,e.target.value)}><option value="reduced">Reduzido · 16 relações / 4 pares</option><option value="normal">Normal · 48 relações / 12 pares</option></select></label>
   <small>CPU limitada, sem LLM adicional, sem varredura em segundo plano. A revisão automática usa o orçamento da tarefa e pode ser adiada.</small>
   <button className="bn-field" disabled={!reviewPrefs||reviewPrefs.mode==="off"||reviewBusy||kernel.bridge!=="pywebview"} onClick={runReview}>{reviewBusy?"Processando…":"Revisar memória do chat ativo"}</button>
   {reviewError&&<p role="alert">{reviewError}</p>}
   {reviewResult&&<div role="status" style={{display:"grid",gap:8}}>
    <strong>{reviewStates[reviewResult.status]||"Estado: "+reviewResult.status}</strong>
    <small>{reviewResult.units} relações · {reviewResult.pairs} pares · {reviewResult.count} propostas{typeof reviewResult.ms==="number"?" · "+reviewResult.ms.toFixed(1)+" ms":""}</small>
    {reviewResult.partial&&<small>Revisão parcial: limite de pares ou apresentação atingido.</small>}
    {reviewResult.proposals.map((p,i)=><div key={i} style={{borderTop:"1px solid var(--edge)",paddingTop:8}}><strong>{p.concepts.join(" ↔ ")}</strong>
     {p.correspondences.map((m,j)=><p key={j}>{m.predicate} ({m.direction==="out"?"saída":"entrada"}): {m.left} ↔ {m.right}</p>)}
     <small>Hipótese estrutural não verificada; nenhuma conexão permanente gravada.</small></div>)}
   </div>}
  </section>
  <section className="bn-settings-card" style={card}>
   <h2 style={{fontSize:20}}>Chaves API</h2>
   <p>As chaves são armazenadas no Gerenciador de Credenciais do Windows, na sua conta local. Não entram no chat, no projeto ou no GitHub. Não são exibidas novamente.</p>
   {apiSlots.map(([id,label])=>{const state=apiKeyState[id];return <div key={id} style={{borderTop:"1px solid var(--edge)",paddingTop:10,display:"grid",gap:8}}>
    <strong>{label}</strong>
    <small role="status">{state?.configured?"Configurada · "+(state.source==="windows_credential_manager"?"cofre do Windows":"variável de ambiente")+" · validade não testada":state?"Não configurada":"Estado ainda não confirmado"}</small>
    <div style={line}>
     <button className="bn-field" disabled={apiKeyBusy||kernel.bridge!=="pywebview"} onClick={()=>apiKeyAction("edit",id)}>{state?.stored?"Substituir chave":"Salvar chave"}</button>
     <button className="bn-field" disabled={apiKeyBusy||kernel.bridge!=="pywebview"} onClick={()=>apiKeyAction("status",id)}>Verificar configuração</button>
     <button className="bn-field" disabled={apiKeyBusy||kernel.bridge!=="pywebview"||!state?.stored} onClick={()=>apiKeyAction("remove",id)}>Remover chave local</button>
    </div></div>})}
   {apiKeyNotice&&<small role="status">{apiKeyNotice}</small>}
   <small>Cada modelo usa sua própria chave, se configurada. Se não houver, usa somente a chave padrão opcional do OpenRouter; nunca a chave do outro modelo. Salvar não envia nada. Variáveis de ambiente anteriores continuam válidas.</small>
  </section>
  <CloudSpecialistPanel kernel={kernel} card={card} line={line}/>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>ChatGPT e colaboração</h2><RemoteChatLauncher kernel={kernel}/></section>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>Organização da Home</h2><p>Arraste os blocos para reorganizá-los dentro de Sistema ou Habilidades.</p><button className="bn-field" disabled={!homeLayout.ready} onClick={homeLayout.reset}>Restaurar disposição original</button>{homeLayout.notice&&<small role="status">{homeLayout.notice}</small>}</section>
 </div>;
}


const CLOUD_ROLE_LABEL={thinking:"Pensamento",action:"Ação · proposta",vision:"Visão",review:"Revisão",general:"Geral"};
const newCloudProfile=()=>({model:"",role:"general",instructions:"",paid:false,prompt_cap:0,completion_cap:0});
const newCloudJob=()=>({model:"",task:"",image:null});
function CloudSpecialistPanel({kernel,card,line}){
 const [models,setModels]=useState([]);
 const [form,setForm]=useState(null);
 const [editing,setEditing]=useState(false);
 const [busy,setBusy]=useState(false);
 const [notice,setNotice]=useState("");
 const [objective,setObjective]=useState("");
 const [jobs,setJobs]=useState([newCloudJob()]);
 const [isPublic,setIsPublic]=useState(false);
 const [paidOK,setPaidOK]=useState(false);
 const [collectionOK,setCollectionOK]=useState(false);
 const [result,setResult]=useState(null);
 const supported=kernel.bridge==="pywebview";
 const validModels=models.filter(m=>m.key_configured);
 const paid=jobs.some(j=>models.find(m=>m.model===j.model)?.paid);
 async function refresh(){
  const r=await kernel.call("cloud_specialist_settings","list");
  if(!r?.ok)throw Error(r?.status||"CATALOG_UNAVAILABLE");
  setModels(r.models||[]);
 }
 useEffect(()=>{if(supported)refresh().catch(()=>setNotice("Catálogo local ainda indisponível."));},[supported,kernel.call]);
 const patchForm=(p)=>setForm(prev=>({...prev,...p}));
 function edit(m){
  setEditing(true);setForm({model:m.model,role:m.role,instructions:m.instructions,paid:m.paid,prompt_cap:m.prompt_cap,completion_cap:m.completion_cap});
 }
 async function save(){
  setBusy(true);setNotice("");
  try{
    const r=await kernel.call("cloud_specialist_settings","save",form);
    if(!r?.ok)throw Error(r?.status||"Não salvo");
    setModels(r.models); const row=r.models.find(m=>m.model===form.model);
    setForm(null);setIsPublic(false);setPaidOK(false);setCollectionOK(false);
    // The secret is never an HTML input or a bridge argument.
    if(row&&!row.key_configured){
      const k=await kernel.call("api_key_settings","edit",row.slot);
      setNotice(k?.status==="SAVED"?"Especialista e chave individual salvos.":"Cadastro salvo; chave ainda não confirmada.");
      await refresh();
    }else setNotice("Especialista salvo.");
  }catch(e){setNotice("Não confirmei o cadastro ("+e.message+").");}
  finally{setBusy(false);}
 }
 async function keyAction(action,slot){
  setBusy(true);setNotice("");
  try{const r=await kernel.call("api_key_settings",action,slot);if(!r?.ok)throw Error(r?.status||"Indisponível");
   await refresh();setNotice(r.status==="CANCELLED"?"Operação cancelada.":"Cofre individual atualizado.");
  }catch(e){setNotice("Cofre não confirmado ("+e.message+").");}finally{setBusy(false);}
 }
 function updateJob(i,patch){
  setJobs(prev=>prev.map((j,n)=>n===i?{...j,...patch}:j));setIsPublic(false);setPaidOK(false);setCollectionOK(false);
 }
 async function chooseImage(i,file){
  if(!file){updateJob(i,{image:null});return;}
  setBusy(true);
  try{
   if(!["image/png","image/jpeg"].includes(file.type)||file.size>8*1024*1024)throw Error();
   const bitmap=await createImageBitmap(file);
   try{
    const scale=Math.min(1,1024/Math.max(bitmap.width,bitmap.height));
    const canvas=document.createElement("canvas");canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
    const ctx=canvas.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
    const image=canvas.toDataURL("image/jpeg",.8);
    if(image.length>1400000)throw Error();
    updateJob(i,{image});setNotice("Imagem selecionada. Somente será enviada no lote confirmado.");
   }finally{bitmap.close();}
  }catch{updateJob(i,{image:null});setNotice("Imagem não aceita. Use PNG/JPEG de até 8 MB.");}
  finally{setBusy(false);}
 }
 async function run(){
  setBusy(true);setResult(null);setNotice("");
  try{
   const r=await kernel.call("cloud_specialist_run",objective,jobs,isPublic,paidOK,collectionOK);
   if(!r?.ok){setNotice("Lote não iniciado: "+(r?.status||"indisponível")+(r?.model?" · "+r.model:""));return;}
   setResult(r.results);setNotice("Lote retornado. Resultados são propostas não verificadas.");
  }catch{setNotice("Resultado do lote não confirmado. Não repetimos chamadas.");}
  finally{setBusy(false);setIsPublic(false);setPaidOK(false);setCollectionOK(false);}
 }
 const canRun=supported&&!busy&&isPublic&&(!paid||paidOK)&&objective.trim()&&jobs.every(j=>j.model&&j.task.trim())&&new Set(jobs.map(j=>j.model)).size===jobs.length;
 return <section className="bn-settings-card" style={card}>
  <h2 style={{fontSize:20}}>Especialistas de nuvem</h2>
  <p>Cadastre modelos de chat pelo ID oficial do <a href="https://openrouter.ai/models" target="_blank" rel="noreferrer">OpenRouter</a>. Cada modelo tem função, instruções e chave próprias. Os dados do cadastro são locais; a chave fica no cofre do Windows.</p>
  <button className="bn-field" disabled={!supported||busy} onClick={()=>{setEditing(false);setForm(newCloudProfile());}}>+ Adicionar modelo</button>
  {form&&<div style={{display:"grid",gap:10,border:"1px solid var(--edge)",padding:12,borderRadius:12}}>
   <label>ID oficial do modelo <input className="bn-field" disabled={editing||busy} value={form.model} maxLength={160} placeholder="autor/modelo:free" onChange={e=>patchForm({model:e.target.value.trim()})}/></label>
   <label>Especialidade <select className="bn-field" disabled={busy} value={form.role} onChange={e=>patchForm({role:e.target.value})}>{Object.entries(CLOUD_ROLE_LABEL).map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
   <label>Instruções individuais (não inclua segredos)<textarea className="bn-field" rows={3} maxLength={1200} disabled={busy} value={form.instructions} onChange={e=>patchForm({instructions:e.target.value})}/></label>
   <label><input type="checkbox" checked={form.paid} disabled={busy} onChange={e=>patchForm({paid:e.target.checked,prompt_cap:0,completion_cap:0})}/> Permitir cobrança neste modelo (exige confirmação em cada lote)</label>
   {form.paid&&<><label>Limite entrada (USD / milhão de tokens) <input type="number" min="0" max="100" step="0.01" value={form.prompt_cap} disabled={busy} onChange={e=>patchForm({prompt_cap:Number(e.target.value)})}/></label>
    <label>Limite saída (USD / milhão de tokens) <input type="number" min="0" max="100" step="0.01" value={form.completion_cap} disabled={busy} onChange={e=>patchForm({completion_cap:Number(e.target.value)})}/></label>
    <small>Limites de tarifa, não de gasto total. Defina também um limite de crédito na chave OpenRouter. Taxas extras não são autorizadas.</small></>}
   <div style={line}><button className="bn-field" disabled={busy||!form.model} onClick={save}>Salvar e configurar chave</button><button className="bn-field" disabled={busy} onClick={()=>setForm(null)}>Cancelar</button></div>
  </div>}
  {models.map(m=><div key={m.model} style={{borderTop:"1px solid var(--edge)",paddingTop:10,display:"grid",gap:8}}>
   <strong style={{overflowWrap:"anywhere"}}>{m.model}</strong><small>{CLOUD_ROLE_LABEL[m.role]} · {m.paid?"Pago":"Somente gratuito"} · {m.key_configured?"Chave individual configurada":"Chave individual ausente"}</small>
   <div style={line}><button className="bn-field" disabled={busy} onClick={()=>edit(m)}>Editar função e instruções</button>
    <button className="bn-field" disabled={busy} onClick={()=>keyAction("edit",m.slot)}>{m.key_stored?"Trocar chave":"Salvar chave"}</button>
    <button className="bn-field" disabled={busy||!m.key_stored} onClick={()=>keyAction("remove",m.slot)}>Remover chave</button></div>
  </div>)}
  <h3>Equipe de especialistas</h3>
  <p>Até três modelos diferentes trabalham em paralelo, cada qual com sua subtarefa. Nenhum acesso à tela, histórico ou memória é enviado automaticamente.</p>
  <label>Objetivo público comum <textarea className="bn-field" rows={3} maxLength={2000} disabled={busy} value={objective} onChange={e=>{setObjective(e.target.value);setIsPublic(false);setPaidOK(false);setCollectionOK(false);}}/></label>
  {jobs.map((j,i)=>{const m=models.find(x=>x.model===j.model);return <div key={i} style={{border:"1px solid var(--edge)",borderRadius:12,padding:12,display:"grid",gap:8}}>
   <div style={line}><strong>Subtarefa {i+1}</strong>{jobs.length>1&&<button className="bn-field" disabled={busy} onClick={()=>{setJobs(prev=>prev.filter((_,n)=>n!==i));setIsPublic(false);setPaidOK(false);setCollectionOK(false);}}>Remover</button>}</div>
   <select className="bn-field" aria-label={"Modelo da subtarefa "+(i+1)} disabled={busy} value={j.model} onChange={e=>updateJob(i,{model:e.target.value,image:null})}><option value="">Selecione um modelo com chave</option>{validModels.map(x=><option key={x.model} value={x.model}>{CLOUD_ROLE_LABEL[x.role]} · {x.model}</option>)}</select>
   <textarea className="bn-field" aria-label={"Descrição da subtarefa "+(i+1)} rows={3} disabled={busy} maxLength={2000} value={j.task} onChange={e=>updateJob(i,{task:e.target.value})} placeholder="O que este especialista deve resolver?"/>
   {m?.role==="vision"&&<label>Imagem pública opcional (PNG/JPEG) <input type="file" accept="image/png,image/jpeg" disabled={busy} onChange={e=>chooseImage(i,e.target.files?.[0])}/>{j.image&&<img src={j.image} alt="Imagem que será enviada" style={{maxWidth:180,maxHeight:100,display:"block"}}/>}</label>}
   {m?.instructions&&<details><summary>Instruções que serão enviadas</summary><p style={{whiteSpace:"pre-wrap"}}>{m.instructions}</p></details>}
   {m?.paid&&<small>Tarifas máximas: entrada USD {m.prompt_cap}/M, saída USD {m.completion_cap}/M.</small>}
  </div>})}
  <button className="bn-field" disabled={busy||jobs.length>=3} onClick={()=>{setJobs(prev=>[...prev,newCloudJob()]);setIsPublic(false);setPaidOK(false);setCollectionOK(false);}}>+ Subtarefa paralela</button>
  <label><input type="checkbox" checked={isPublic} disabled={busy} onChange={e=>setIsPublic(e.target.checked)}/> Confirmo que o objetivo, subtarefas, instruções e imagens selecionadas são públicos e podem ser enviados ao OpenRouter e aos provedores.</label>
  <label><input type="checkbox" checked={collectionOK} disabled={busy} onChange={e=>setCollectionOK(e.target.checked)}/> Aceito que provedores coletem e usem os dados públicos deste lote (necessário em alguns modelos gratuitos NVIDIA). Nunca envie conteúdo privado, pessoal ou confidencial. Se desmarcado, proibimos provedores que coletam dados.</label>
  {paid&&<label><input type="checkbox" checked={paidOK} disabled={busy} onChange={e=>setPaidOK(e.target.checked)}/> Autorizo cobrança pelos modelos pagos selecionados neste lote, dentro das tarifas configuradas.</label>}
  <button className="bn-field" disabled={!canRun} onClick={run}>{busy?"Processando…":"Executar equipe em paralelo"}</button>
  {notice&&<small role="status">{notice}</small>}
  {result&&<div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:10}}>{result.map(r=><div key={r.model} style={{border:"1px solid var(--edge)",borderRadius:12,padding:12,overflowWrap:"anywhere"}}>
   <strong>{CLOUD_ROLE_LABEL[r.role]} · {r.model}</strong><p>{r.status}{typeof r.elapsed_s==="number"?" · "+r.elapsed_s+" s":""}{typeof r.cost_usd_reported==="number"?" · USD "+r.cost_usd_reported:" · custo não confirmado"}</p>
   {r.text&&<p style={{whiteSpace:"pre-wrap"}}>{r.text}</p>}<small>Não comprova execução ou aprendizagem.</small>
  </div>)}</div>}
 </section>;
}
