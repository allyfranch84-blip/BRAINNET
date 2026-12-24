import React from 'react';
import ThemePicker from './ThemePicker';
import ChatChatPanel from './ChatChatPanel';
import {ChatArchiveMenu,dragConversation} from './ChatWorkspace';
import {Home,MessageSquare,NotebookPen,Network,Activity,Workflow,Terminal,Mic,MicOff,Menu,Code2,Globe,Settings,Waves,Eye} from 'lucide-react';
const navIcons={home:Home,chat:MessageSquare,notes:NotebookPen,semantic:Network,waves:Waves,vision:Eye,telemetry:Activity,automations:Workflow,editor:Code2,navigation_lab:Globe,settings:Settings};

export const WORKSPACE_LABELS={home:'Início',chat:'Conversa',notes:'Notas',semantic:'Rede semântica',waves:'Ondas',vision:'Visão ao vivo',telemetry:'Telemetria',automations:'Automações',schema:'Painel',editor:'Editor de código',navigation_lab:'Treino de navegação',settings:'Configurações'};
const names=(id,skills=[])=>WORKSPACE_LABELS[id]||skills.find(s=>s.id===id)?.name||id;
export function WorkspaceSidebar({expanded,onToggle,view,onNavigate,skills,voice,archive,pending,consoleOpen,onToggleConsole}){
  const item=id=>{const Icon=navIcons[id]||Workflow;return <button key={id} title={names(id,skills)} aria-current={view===id?'page':undefined} onClick={()=>onNavigate(id)}><Icon size={expanded?18:22}/>{expanded&&<span>{names(id,skills)}</span>}</button>;};
  return <aside className={"bn-side"+(expanded?"":" bn-side-compact")} style={{width:expanded?205:66}}><button onClick={onToggle} aria-expanded={expanded} aria-label="Menu"><Menu size={expanded?19:23}/>{expanded&&<span>BRAINNET</span>}</button>
    {expanded?<details open><summary>Workspace</summary>{['home','chat','settings'].map(item)}</details>:<div className="bn-side-icon-group">{['home','chat','settings'].map(item)}</div>}
    {expanded?<details open><summary>Especialistas</summary>{['notes','editor','vision'].map(item)}</details>:<div className="bn-side-icon-group">{['notes','editor','vision'].map(item)}</div>}
    {expanded&&archive&&<details className="bn-sidebar-chats" open><summary>Conversas comuns</summary><ChatArchiveMenu archive={archive} pending={pending} onNavigate={()=>onNavigate('chat')}/></details>}
    {expanded?<details><summary>Cognição</summary>{['semantic','waves'].map(item)}</details>:<div className="bn-side-icon-group">{['semantic','waves'].map(item)}</div>}
    {expanded?<details><summary>Sistema</summary>{item('telemetry')}<button aria-pressed={consoleOpen} onClick={onToggleConsole}><Terminal size={18}/>Logs</button></details>:<div className="bn-side-icon-group">{item('telemetry')}<button title="Logs" aria-label="Logs" aria-pressed={consoleOpen} onClick={onToggleConsole}><Terminal size={22}/></button></div>}
    {expanded?<details><summary>Habilidades</summary>{item('automations')}{skills.filter(s=>!['automations','web_search'].includes(s.id)).map(s=>item(s.id))}</details>:<div className="bn-side-icon-group">{item('automations')}</div>}
    <div style={{marginTop:'auto'}}><button title={voice.active?"Desligar microfone":"Ligar microfone"} aria-label={voice.active?"Desligar microfone":"Ligar microfone"} disabled={voice.busy} aria-pressed={voice.active} onClick={voice.onToggle}>{voice.active?<Mic size={expanded?18:22}/>:<MicOff size={expanded?18:22}/> } {expanded&&(voice.active?'Desligar mic':'Ligar mic')}</button></div>
  </aside>;
}
export function WorkspaceTabs({tabs,view,onNavigate,onClose,skills,archive,pending,onChatTab,onCloseChat,browserTabs=[],onCloseBrowser,onNewBrowser,noteTabs=[],onNoteTab,onCloseNote,onDropTab}){
 const blocked=pending||archive?.busy;
 return <nav className="bn-tabs" aria-label="Abas do workspace" onDragOver={e=>{if(Array.from(e.dataTransfer.types).includes('application/x-brainnet-tab')){e.preventDefault();e.dataTransfer.dropEffect='copy';}}} onDrop={e=>{const raw=e.dataTransfer.getData('application/x-brainnet-tab');if(!raw)return;e.preventDefault();try{onDropTab?.(JSON.parse(raw));}catch{}}}>
 {tabs.filter(id=>id!=='chat').map(id=><div key={id} className="bn-tab" data-active={view===id}><button onClick={()=>onNavigate(id)} aria-current={view===id?'page':undefined}>{names(id,skills)}</button>{id!=='home'&&<button aria-label={'Fechar '+names(id,skills)} onClick={()=>onClose(id)}>×</button>}</div>)}
 {archive?.openIds.map(id=>{const label=archive.rows.find(x=>x.id===id)?.title||'Nova conversa';const selected=view==='chat'&&archive.id===id;
 return <div key={id} className="bn-tab bn-conversation-tab" data-active={selected}><button type="button" title={label+" · arraste sobre outra conversa para dividir"} draggable={!blocked} onDragStart={e=>dragConversation(e,id)} disabled={blocked} aria-current={selected?'page':undefined} onClick={()=>onChatTab(id)}>{label}</button><button type="button" disabled={blocked} title="Fechar aba (não remove conversa)" aria-label={'Fechar aba '+label} onClick={()=>onCloseChat(id)}>×</button></div>;})}
 {noteTabs.map(t=><div key={'note-'+t.id} className="bn-tab bn-conversation-tab" data-active={view==='note-'+t.id}><button title={t.title} onClick={()=>onNoteTab(t.id,t.title)}>▤ {t.title}</button><button title="Fechar aba (não exclui nota)" aria-label={'Fechar nota '+t.title} onClick={()=>onCloseNote(t.id)}>×</button></div>)}
 {browserTabs.map(t=><div key={t.id} className="bn-tab bn-browser-tab" data-active={view===t.id}><button type="button" title={t.title} onClick={()=>onNavigate(t.id)}>🌐 {t.title}</button><button type="button" title="Fechar somente aba web" aria-label={'Fechar navegador '+t.title} onClick={()=>onCloseBrowser(t.id)}>×</button></div>)}
 <button className="bn-new-tab" type="button" title="Nova aba de navegador" aria-label="Nova aba de navegador" disabled={browserTabs.length>=3} onClick={onNewBrowser}>🌐+</button>
 <button className="bn-new-tab" type="button" title="Nova conversa" aria-label="Nova conversa" disabled={blocked||!archive?.id} onClick={async()=>{if(await archive.create())onNavigate('chat');}}>+</button>
 </nav>;
}
export function WorkspaceHome({theme,onToggleTheme,lite,setLite,onNavigate,showPointers,setShowPointers,kernel,onToggleWidget}){
 return <div className="bn-home"><h1>BRAINNET</h1><p>Workspace cognitivo local</p><section><h2>Trabalho</h2><div className="bn-actions"><button onClick={()=>onNavigate('chat')}>Conversa</button><button onClick={()=>onNavigate('notes')}>Notas</button><button onClick={()=>onNavigate('telemetry')}>Telemetria</button></div></section>
 <section><h2>Aparência</h2><label>Tema <ThemePicker theme={theme} onToggle={onToggleTheme}/></label><label><input type="checkbox" checked={lite} onChange={e=>setLite(e.target.checked)}/> Modo leve</label><label><input type="checkbox" checked={showPointers} onChange={e=>setShowPointers(e.target.checked)}/> Mostrar ações de ponteiro pendentes</label><button onClick={onToggleWidget} disabled={kernel.bridge!=='pywebview'}>Abrir Hotbar</button></section></div>;
}
export function CognitiveStatus({type,task,conversationStatus,skills,kernel}){
 if(type==='automations')return <div className="bn-home"><h2>Automações</h2><ChatChatPanel kernel={kernel}/><small>Conexão por consulta autorizada, não uma rotina de inferência agendada.</small></div>;
 if(type==='semantic')return <div className="bn-home"><h2>Rede semântica</h2><p>Conceitos, relações e habilidades generalizáveis. A ponte de treinamento não está disponível nesta versão. Notas são independentes da rede semântica.</p></div>;
 return <div className="bn-home"><h2>Estado cognitivo</h2><p>Dados da última tarefa recebida da ponte. Não representa atividade neural.</p><dl><dt>Modelo configurado</dt><dd>{conversationStatus?.model||'Indisponível'} (disponibilidade não verificada)</dd><dt>Última tarefa</dt><dd>{task?.budget?.task_id||'Nenhuma recebida'}</dd><dt>Fase</dt><dd>{task?.phase||'Indisponível'}</dd><dt>Resultado</dt><dd>{task?.result_status||'Não confirmado'}</dd><dt>Habilidades anunciadas</dt><dd>{skills.length}</dd></dl></div>;
}
export function VoiceReview({draft,setDraft,onSend,pending,status}){
 return <>{status?.error&&<p role="status" className="bn-voice">{status.error}</p>}{draft!==null&&<form className="bn-voice" onSubmit={e=>{e.preventDefault();if(!pending&&draft.trim()){onSend(draft.trim());setDraft(null);}}}><label htmlFor="bn-voice-draft">Transcrição de voz · confirme ações ou corrija o pedido.</label><input id="bn-voice-draft" value={draft} onChange={e=>setDraft(e.target.value)} className="bn-field"/><button disabled={pending||!draft.trim()}>Confirmar e enviar</button><button type="button" onClick={()=>setDraft(null)}>Descartar</button></form>}</>;
}
