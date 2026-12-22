import React, {useEffect,useRef,useState} from 'react';
import RichText from './RichText';
import KnowledgeGraph from './KnowledgeGraph';

import {FolderPlus,FilePlus2,Folder,FolderOpen,FileText,Network,PanelLeft,Trash2} from 'lucide-react';
import {FlowEditor,readFlows,writeFlows} from './StructuredVisual';
import {validVisual} from './visualSchema.mjs';

const field='bn-field';
const treeKey='brainnet.notes.tree.v1';
function readTree(){
  try{
    const value=JSON.parse(localStorage.getItem(treeKey));
    if(Array.isArray(value?.paths)&&value.paths.every(p=>typeof p==='string')&&value.files)return value;
  }catch { /* Notes remain accessible if storage is disabled. */ }
  return {paths:[],files:{}};
}

export default function WorkspaceNotes({kernel,initialNoteId=null,onOpenTab,onDeleted,onDirtyChange,onContextChange}) {
  const [rows,setRows]=useState([]),[query,setQuery]=useState(''),[note,setNote]=useState(null);
  const [title,setTitle]=useState(''),[body,setBody]=useState(''),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);
  const [preview,setPreview]=useState(false),[map,setMap]=useState(false),[confirm,setConfirm]=useState(null);
  const [linkTitle,setLinkTitle]=useState('');
  const serial=useRef(false), searchSerial=useRef(0);
  const [tree,setTree]=useState(readTree),[folder,setFolder]=useState(''),[closed,collapse]=useState([]);
  const [naming,rename]=useState(null),[hidden,hide]=useState(false);
  const [flows,setFlows]=useState([]),[original,remember]=useState('');
  const changed=JSON.stringify(flows)!==original;
  const encoded=writeFlows(body,flows);
  const dirty=note!==null&&(changed||body!==note.body||title!==note.title||!note.id);
  useEffect(()=>{
    function update(){
      const next=readTree();
      setTree(next);
      setFolder(f=>next.paths.includes(f)?f:'');
    }
    window.addEventListener(treeKey,update);
    window.addEventListener('storage',update);
    return ()=>{window.removeEventListener(treeKey,update);window.removeEventListener('storage',update);};
  },[]);
  function commit(next){
    try{
      localStorage.setItem(treeKey,JSON.stringify(next));
      window.dispatchEvent(new Event(treeKey));
      return true;
    }catch{setStatus('Não foi possível salvar as pastas neste dispositivo.');return false;}
  }
  function addFolder(e){
    e.preventDefault();
    const name=naming.trim(), path=folder?folder+'/'+name:name;
    if(!name||name.includes('/')||path.length>500){setStatus('Escolha um nome curto sem barras.');return;}
    if(tree.paths.some(p=>p.toLowerCase()===path.toLowerCase())){setStatus('Esta pasta já existe.');return;}
    if(commit({...tree,paths:[...tree.paths,path].sort((a,b)=>a.localeCompare(b,'pt'))})){
      collapse(closed.filter(p=>p!==folder));setFolder(path);rename(null);setStatus('');
    }
  }
  function assign(id,path){
    return commit({...tree,files:{...tree.files,[id]:path}});
  }
  function target(path){
    return {
      onDragOver:e=>{if(e.dataTransfer.types.includes('application/x-bn-note')){e.preventDefault();e.dataTransfer.dropEffect='move';}},
      onDrop:e=>{
        const id=e.dataTransfer.getData('application/x-bn-note');
        if(rows.some(r=>r.id===id)){
          e.preventDefault();e.stopPropagation();
          if(assign(id,path)){setFolder(path);collapse(closed.filter(p=>p!==path));}
        }
      }
    };
  }
  function branch(parent){
    const children=tree.paths.filter(p=>p.slice(0,Math.max(0,p.lastIndexOf('/')))===parent);
    return <>
      {children.map(path=>{
        const folded=closed.includes(path)&&!query, Icon=folded?Folder:FolderOpen;
        return <div key={path}>
          <button className="bn-tree-item" {...target(path)} title={path} aria-expanded={!folded} aria-current={folder===path}
            onClick={()=>{setFolder(path);collapse(folded?closed.filter(p=>p!==path):folder===path?[...closed,path]:closed);}}>
            <Icon size={15}/><span>{path.split('/').at(-1)}</span>
          </button>
          {!folded&&<div className="bn-branch">{branch(path)}</div>}
        </div>;
      })}
      {rows.filter(r=>(tree.paths.includes(tree.files[r.id])?tree.files[r.id]:'')===parent).map(r=>
        <div className="bn-file" key={r.id}>
          <button className="bn-tree-item" draggable={!busy} onDragStart={e=>{
            e.dataTransfer.setData('application/x-bn-note',r.id);
            e.dataTransfer.setData('application/x-brainnet-tab',JSON.stringify({kind:'note',id:r.id,title:r.title}));
            e.dataTransfer.effectAllowed='copyMove';
          }} title={r.title} aria-current={note?.id===r.id} disabled={busy}
            onClick={()=>{setFolder(parent);setMap(false);if(initialNoteId&&initialNoteId!==r.id)onOpenTab?.(r.id,r.title);else open(r.id);}}
            onDoubleClick={()=>onOpenTab?.(r.id,r.title)}><FileText size={14}/><span>{r.title}</span></button>
          <button disabled={busy||dirty} aria-label={'Excluir '+r.title} title="Excluir nota" onClick={()=>setConfirm(r)}><Trash2 size={13}/></button>
        </div>)}
    </>;
  }
  const draftFolder=useRef('');
  async function refresh(q=query){
    const id=++searchSerial.current;
    const r=await kernel.call('workspace_notes_list',q);
    if(id!==searchSerial.current)return;
    if(r?.ok===true)setRows(r.notes); else setStatus(r?.error||'Banco indisponível');
  }
  useEffect(()=>{const id=setTimeout(()=>refresh(query),180);return()=>{clearTimeout(id);++searchSerial.current;};},[query,kernel.call]);
  useEffect(()=>{const reload=e=>{refresh(query);if(e.detail?.deleted&&note?.id===e.detail.id&&!dirty){setNote(null);setTitle('');setBody('');setStatus('Nota excluída');}};window.addEventListener("aios:notes_changed",reload);return()=>window.removeEventListener("aios:notes_changed",reload);},[query,kernel.call,note?.id,dirty]);
  function load(n){
    const parsed=readFlows(n.body);
    setFlows(parsed.flows);remember(JSON.stringify(parsed.flows));
    n={...n,body:parsed.body};
    setPreview(!!n.id);setNote(n);setTitle(n.title);setBody(n.body);}
  async function open(id){
    if(serial.current)return;
    if(dirty){setStatus('Salve ou descarte a edição antes de trocar de nota.');return;}
    serial.current=true;setBusy(true);
    try{const r=await kernel.call('workspace_note_get',id);if(r?.ok===true){load(r.note);setStatus('');}else setStatus(r?.error||'Nota indisponível');}finally{serial.current=false;setBusy(false);}
  }
  useEffect(()=>{if(initialNoteId)open(initialNoteId);},[initialNoteId,kernel.call]);
  useEffect(()=>{onDirtyChange?.(dirty);},[dirty,onDirtyChange]);
  useEffect(()=>{onContextChange?.(map?null:note?.id||null);},[note?.id,map,onContextChange]);
  async function remove(){
    if(!confirm||serial.current||dirty)return;
    serial.current=true;setBusy(true);
    try{const r=await kernel.call('workspace_note_delete',confirm.id,confirm.revision);
      if(!r?.ok){setStatus(r?.error||'Não foi possível excluir');return;}
      if(note?.id===confirm.id){setNote(null);setTitle('');setBody('');}
      if(tree.files[confirm.id])assign(confirm.id,'');
      setConfirm(null);setStatus('Nota excluída');onDeleted?.(confirm.id);await refresh();
    }finally{serial.current=false;setBusy(false);}
  }
  function create(){if(serial.current)return;if(dirty){setStatus('Salve ou descarte a edição atual.');return;}draftFolder.current=folder;collapse(closed.filter(p=>p!==folder));load({id:null,title:'',body:'',revision:0,links:[],backlinks:[]});setStatus('Nova nota ainda não salva');}
  async function save(){if(serial.current||!note)return;serial.current=true;setBusy(true);
    try{const r=await kernel.call('workspace_note_save',note.id,title,encoded,note.revision);if(r?.ok===true){load(r.note);setStatus('Salva no banco local');
      if(!note.id&&draftFolder.current&&tree.paths.includes(draftFolder.current))assign(r.note.id,draftFolder.current);
      window.dispatchEvent(new CustomEvent('aios:notes_changed'));await refresh();}else setStatus(r?.error||'Não foi possível salvar');}finally{serial.current=false;setBusy(false);}}
  useEffect(()=>{if(!dirty)return;const warn=e=>{e.preventDefault();e.returnValue='';};window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn);},[dirty]);
  function renderFlows(){
    return flows.map((flow,i)=><FlowEditor key={(note.id||'draft')+'-'+flows.length+'-'+i} data={flow}
      onChange={preview||busy?null:value=>setFlows(list=>list.map((v,j)=>i===j?value:v))}
      onRemove={()=>setFlows(list=>list.filter((_,j)=>j!==i))}/>);
  }
  return <div className="bn-notes bn-tree" data-hidden={hidden} aria-label="Notas locais">
    <aside>
      <div className="bn-tree-tools">
        <button title={hidden?'Mostrar árvore':'Recolher árvore'} onClick={()=>hide(!hidden)}><PanelLeft size={16}/></button>
        {!hidden&&<>
          <button title={'Nova nota em '+(folder||'Notas')} aria-label="Nova nota" onClick={()=>{setMap(false);create();}} disabled={busy||!!initialNoteId}><FilePlus2 size={16}/></button>
          <button title={'Nova pasta em '+(folder||'Notas')} aria-label="Nova pasta" onClick={()=>rename(naming===null?'':null)}><FolderPlus size={16}/></button>
          <button title="Mapa de notas e links" onClick={()=>setMap(v=>!v)}><Network size={16}/></button>
        </>}
      </div>
      {!hidden&&<>
        <input className={field} value={query} maxLength={200} onChange={e=>setQuery(e.target.value)} placeholder="Buscar notas" aria-label="Buscar notas"/>
        <div><button className="bn-tree-item" {...target('')} aria-current={!folder} onClick={()=>setFolder('')}>Notas</button>
        {naming!==null&&<form onSubmit={addFolder}>
          <small>{folder||'Notas'} /</small><input autoFocus className={field} aria-label="Nome da pasta" placeholder="Nome da pasta" value={naming} maxLength={64} onChange={e=>rename(e.target.value)} onKeyDown={e=>{if(e.key==='Escape')rename(null);}}/>
          <button>Criar</button><button type="button" onClick={()=>rename(null)}>Cancelar</button>
        </form>}
        {branch('')}</div>
        {folder&&!tree.paths.some(p=>p.startsWith(folder+'/'))&&!Object.values(tree.files).includes(folder)&&
          <button onClick={()=>commit({...tree,paths:tree.paths.filter(p=>p!==folder)})}>Excluir pasta vazia</button>}
      </>}
      {confirm&&<div className="bn-delete-confirm" role="alertdialog" aria-label="Excluir nota"><p>Excluir “{confirm.title}”? Os links de outras notas serão preservados, mas deixarão de resolver.</p><button disabled={busy||dirty} onClick={remove}>Excluir</button><button onClick={()=>setConfirm(null)}>Cancelar</button></div>}
    </aside>
    <section><p role="status">{status}{dirty?' · alterações não salvas':''}</p>
      {map?<KnowledgeGraph kernel={kernel} kind="notes" onOpen={id=>{setMap(false);if(initialNoteId&&initialNoteId!==id)onOpenTab?.(id);else open(id);}}/>:note?<><input className={field} value={title} maxLength={160} disabled={busy} onChange={e=>setTitle(e.target.value)} placeholder="Título da nota" aria-label="Título da nota"/>
      <div className="bn-actions">{note.id&&<button onClick={()=>onOpenTab?.(note.id,note.title)}>Abrir em aba</button>}<button onClick={()=>setPreview(v=>!v)}>{preview?"Editar":"Visualizar Markdown"}</button>{!preview&&<button disabled={busy} onClick={()=>setFlows([...flows,{version:1,type:'diagram',title:'Fluxograma',nodes:[{id:'start',label:'Início',shape:'end',x:0,y:0}],edges:[]}])}>+ Diagrama</button>}
      <button onClick={save} disabled={busy||!title.trim()||!dirty||!flows.every(validVisual)||encoded.length>200000}>Salvar</button><button disabled={busy||!dirty} onClick={()=>{if(note.id)load(note);else{setNote(null);setTitle('');setBody('');}setStatus('Edição descartada');}}>Descartar edição</button></div>
      {!preview&&<textarea className={field} value={body} maxLength={200000} disabled={busy} onChange={e=>setBody(e.target.value)} placeholder="Escreva aqui ou adicione um diagrama" aria-label="Conteúdo da nota"/>}
      {!flows.every(validVisual)&&<small>Preencha o nome do diagrama e os textos dos blocos.</small>}
      {encoded.length>200000&&<small>Nota acima de 200.000 caracteres.</small>}
      {!preview&&renderFlows()}
      <article className="bn-preview" aria-label={preview?"Nota em Markdown":"Prévia Markdown da edição"}>{!preview&&<small>Prévia ao vivo (a edição ainda não foi salva)</small>}<RichText text={body} kernel={kernel} onNote={name=>{const link=note.links.find(l=>l.title.toLowerCase()===name.toLowerCase());if(link?.id)open(link.id);else setStatus("Nota referenciada não encontrada.");}}/></article>
      {preview&&renderFlows()}
      <div className="bn-actions"><select className="bn-field" aria-label="Nota para vincular" value={linkTitle} onChange={e=>setLinkTitle(e.target.value)}><option value="">Escolher nota para vincular</option>{rows.filter(r=>r.id!==note.id).map(r=><option key={r.id} value={r.title}>{r.title}</option>)}</select><button disabled={busy||!linkTitle} onClick={()=>{setBody(b=>b+"\n[["+linkTitle+"]]\n");setLinkTitle("");setPreview(false);}}>Inserir link</button><button disabled={!note.id||dirty||busy} onClick={()=>{window.dispatchEvent(new CustomEvent("aios:note_context",{detail:{title:note.title}}));}}>Conversar sobre nota salva</button></div>
      <small>O chat usa a versão salva.</small>
      {!!note.links.length&&<h3>Links</h3>}<div className="bn-actions">{note.links.map((l,i)=><button key={i} disabled={!l.id||busy} onClick={()=>open(l.id)}>{l.title}{!l.id?' (não criada)':''}</button>)}</div>
      {!!note.backlinks.length&&<h3>Referências a esta nota</h3>}<div className="bn-actions">{note.backlinks.map(l=><button key={l.id} disabled={busy} onClick={()=>open(l.id)}>{l.title}</button>)}</div></>:<p>Selecione uma nota ou <button disabled={!!initialNoteId} onClick={create}>+ Nova nota</button></p>}
    </section></div>;
}
