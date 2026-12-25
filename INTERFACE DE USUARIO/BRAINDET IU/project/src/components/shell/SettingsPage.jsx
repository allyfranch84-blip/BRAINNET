import React, {useEffect,useState} from "react";
import {GLASS_OPTIONS} from "./useShellSettings";
import ThemePicker from "./ThemePicker";
import RemoteChatLauncher from "./RemoteChatLauncher";
export default function SettingsPage({theme,onToggleTheme,browserPreference,onBrowserPreference,browserPreferenceError,autoMemory,onAutoMemory,lite,onLite,glass,onGlass,showPointers,onShowPointers,onHotbar,kernel,homeLayout,onBack}){
 const apiSlots=[["openrouter","OpenRouter · padrão opcional"],["openrouter_super","Nemotron 3.5 Super VL · chave individual"],["openrouter_ultra","Nemotron 3 Ultra · chave individual"]];
 const [apiKeyState,setApiKeyState]=useState({});
 const [apiKeyBusy,setApiKeyBusy]=useState(false);
 const [apiKeyNotice,setApiKeyNotice]=useState("");
 useEffect(()=>{let live=true;Promise.all(["openrouter","openrouter_super","openrouter_ultra"].map(async id=>[id,await kernel.call("api_key_settings","status",id)])).then(rows=>{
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
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>ChatGPT e colaboração</h2><RemoteChatLauncher kernel={kernel}/></section>
  <section className="bn-settings-card" style={card}><h2 style={{fontSize:20}}>Organização da Home</h2><p>Arraste os blocos para reorganizá-los dentro de Sistema ou Habilidades.</p><button className="bn-field" disabled={!homeLayout.ready} onClick={homeLayout.reset}>Restaurar disposição original</button>{homeLayout.notice&&<small role="status">{homeLayout.notice}</small>}</section>
 </div>;
}
