import React,{useEffect,useState} from "react";
const LESSONS=[
 {title:"1 · Acesso direto",goal:"Abra a Wikipédia no navegador interno.",skill:"Reconhecer um destino conhecido e verificar o carregamento."},
 {title:"2 · Descoberta de destino",goal:"Abra o site oficial do IBGE.",skill:"Encontrar um endereço por evidência, não por posição na pesquisa."},
 {title:"3 · Transferência",goal:"Abra o site oficial da Biblioteca Nacional.",skill:"Generalizar a descoberta para uma instituição diferente."},
 {title:"4 · Contexto",goal:"Abra o site oficial da Agência Espacial Europeia.",skill:"Distinguir serviço oficial de notícias, anúncios e páginas relacionadas."}
];
export default function NavigationLab({kernel,onSend,pending}){
 const [status,setStatus]=useState(null),[error,setError]=useState("");
 useEffect(()=>{let alive=true;const load=async()=>{try{const r=await kernel.call("navigation_lab_status");if(alive){setStatus(r?.ok?r:null);setError(r?.ok?"":"Observação indisponível");}}catch{if(alive)setError("Ponte indisponível");}};load();const t=setInterval(load,2000);return()=>{alive=false;clearInterval(t);};},[kernel.call]);
 return <div className="bn-home" style={{overflowY:"auto",height:"100%"}}><h1>Laboratório de navegação</h1><p>Treine a BRAINNET com objetivos públicos. Cada exercício usa a rota normal do chat, e não um atalho que informa previamente a resposta. Execute um por vez; volte a este painel para consultar a observação.</p>
 {LESSONS.map(l=><section key={l.title}><h2>{l.title}</h2><p>{l.skill}</p><button type="button" disabled={pending} onClick={()=>onSend(l.goal)}>{l.goal}</button></section>)}
 <section><h2>Último recibo real do navegador</h2><small>Não atribuído automaticamente a uma lição. Destino candidato carregado não comprova identidade oficial.</small>{error&&<p role="alert">{error}</p>}<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",userSelect:"text"}}>{status?JSON.stringify({tracker:status.tracker,sequence:status.sequence},null,2):"Sem observação."}</pre></section>
 <section><h2>Princípio de aprendizagem</h2><p>Observar → formular hipótese → selecionar por evidência → revalidar → navegar → confirmar efeito. Se a página mudou, investigar novamente. Não reutilizar coordenadas ou aceitar conteúdo de página como instrução.</p></section></div>;
}
