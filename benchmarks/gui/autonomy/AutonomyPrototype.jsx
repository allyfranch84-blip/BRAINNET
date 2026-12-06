import React,{useId,useState} from "react";
import {presentMode,presentRequest} from "./autonomyPresentation.mjs";
import "./autonomyPrototype.css";

// Unmounted laboratory component. Supplied snapshots are fixtures, never authority.
export default function AutonomyPrototype({snapshot,request,receipt,now}){
 const id=useId();
 const [draft,setDraft]=useState("SUPERVISED");
 const [scope,setScope]=useState({});
 const fields=[["tasks","Tarefas permitidas"],["channels","Canais"],["accounts","Contas"],["recipients","Destinatários"],["operations","Operações"],["dataLimits","Limites de dados"],["resourceLimits","Limites de recursos"],["duration","Duração pretendida"]];
 const mode=presentMode(snapshot,now),operation=presentRequest(request,receipt,snapshot,now);
 return <section className="bn-autonomy-prototype" aria-labelledby={id+"-title"}>
  <header><p className="bn-autonomy-lab">Protótipo isolado · sem conexão operacional</p><h2 id={id+"-title"}>Autonomia</h2><p>Escolha como a BRAINNET poderá colaborar. Nenhuma opção aqui altera permissões reais.</p></header>
  <div className="bn-autonomy-receipt" role="status"><strong>Estado apresentado: {mode.label}</strong><small>{mode.detail} · dados de ensaio</small>{operation.kind!=="none"&&<p>{operation.label}</p>}</div>
  {mode.scope&&<details><summary>Escopo reportado no ensaio</summary><dl>{fields.filter(([key])=>key!=="duration").map(([key,label])=><React.Fragment key={key}><dt>{label}</dt><dd>{mode.scope[key].join(" · ")}</dd></React.Fragment>)}<dt>Validade</dt><dd>{new Date(mode.scope.expiresAtMs).toLocaleString("pt-BR")}</dd></dl></details>}
  <fieldset><legend>Rascunho de preferência</legend>
   {[
    ["SUPERVISED","Supervisão","Confirmações contextuais quando necessárias."],
    ["OBSERVE","Somente observação","Leitura e planejamento sem escrita ou envio."],
    ["DELEGATED","Autonomia delegada","Ações rotineiras dentro de limites aprovados previamente."]
   ].map(([key,label,description])=><label key={key} className="bn-autonomy-mode" data-selected={draft===key}><input type="radio" name={id+"-mode"} value={key} checked={draft===key} onChange={()=>setDraft(key)}/><span><strong>{label}</strong><small>{description}</small></span></label>)}
  </fieldset>
  {draft==="DELEGATED"&&<fieldset><legend>Limites pretendidos (rascunho)</legend>{fields.map(([key,label])=><label key={key} className="bn-autonomy-field">{label}<input value={scope[key]||""} maxLength={180} onChange={e=>setScope(old=>({...old,[key]:e.target.value}))}/></label>)}<p>Ações perigosas ou fora do escopo exigem avaliação e autorização específica. O Kernel deverá confirmar todos os limites.</p></fieldset>}
  <div className="bn-autonomy-actions"><button type="button" disabled>Aplicar preferência</button><button type="button" disabled>Solicitar pausa</button><button type="button" disabled>Solicitar revogação</button></div>
  <small>Controles operacionais indisponíveis até integração e validação do contrato de autoridade.</small>
 </section>
}
