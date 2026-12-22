import React, {useEffect,useRef,useState} from 'react';
import RichText from './RichText';
import KnowledgeGraph from './KnowledgeGraph';

import {FolderPlus,FilePlus2,Folder,FolderOpen,FileText,Network,PanelLeft,Trash2} from 'lucide-react';
import {NoteVisual,readFlows,writeFlows} from './StructuredVisual';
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

// The source remains Markdown. Only the line at the caret exposes delimiters.
function LiveMarkdown({body,change,disabled,kernel,onNote,onResource,insertRef}){
  const [line,setLine]=useState(null);
  const lines=body.split('\n');
  const area=useRef(null), next=useRef(null), last=useRef(null);
  const all=line===-1;
  const start=line===null||all?0:lines.slice(0,line).join('\n').length+(line?1:0);
  const value=all?body:lines[line]??'';
  const end=start+value.length;
  function activate(i,column){
    if(disabled)return;
    next.current=column;
    setLine(i);
    if(line===i&&area.current){
      area.current.focus();area.current.setSelectionRange(column,column);next.current=null;
    }
  }
  React.useLayoutEffect(()=>{
    const el=area.current;
    if(!el)return;
    el.style.height='0px';
    el.style.height=el.scrollHeight+'px';
    if(next.current!==null){
      el.focus({preventScroll:true});
      el.setSelectionRange(next.current,all?value.length:next.current);
      next.current=null;
      el.scrollIntoView({block:'nearest'});
    }
  },[line,body]);
  React.useLayoutEffect(()=>{
    insertRef.current=text=>{
      const [a,b]=last.current||[body.length,body.length];
      const updated=body.slice(0,a)+text+body.slice(b);
      if(updated.length>200000)return;
      change(updated);
      const pos=a+text.length;
      last.current=[pos,pos];
      const before=updated.slice(0,pos).split('\n');
      activate(before.length-1,before.at(-1).length);
    };
    return ()=>{insertRef.current=null;};
  });
  function replace(a,b,text,position){
    const updated=body.slice(0,a)+text+body.slice(b);
    if(updated.length>200000)return;
    change(updated);
    last.current=[position,position];
    const before=updated.slice(0,position).split('\n');
    if(all||text.includes('\n')||a!==start||b!==end){
      next.current=before.at(-1).length;
      setLine(before.length-1);
    }
  }
  function key(e){
    const {selectionStart:a,selectionEnd:b}=e.currentTarget;
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'){
      if(!all){e.preventDefault();activate(-1,0);}
      return;
    }
    if(e.key==='Escape'){e.currentTarget.blur();return;}
    if(all||e.nativeEvent.isComposing||e.shiftKey||a!==b)return;
    if((e.key==='ArrowUp'||(e.key==='ArrowLeft'&&!a))&&line>0){
      e.preventDefault();activate(line-1,e.key==='ArrowUp'?Math.min(a,lines[line-1].length):lines[line-1].length);
    }else if((e.key==='ArrowDown'||(e.key==='ArrowRight'&&a===value.length))&&line<lines.length-1){
      e.preventDefault();activate(line+1,e.key==='ArrowDown'?Math.min(a,lines[line+1].length):0);
    }else if(e.key==='Backspace'&&!a&&start){
      e.preventDefault();replace(start-1,start,'',start-1);
    }else if(e.key==='Delete'&&a===value.length&&end<body.length){
      e.preventDefault();replace(end,end+1,'',end);
    }
  }
  function rendered(from,to){
    if(from>=to)return null;
    return <div onClick={e=>{
      if(e.target.closest('a,button')||window.getSelection()?.toString())return;
      e.stopPropagation();
      const block=e.target.closest('[data-source-line]');
      let i=block?from+Number(block.dataset.sourceLine)-1:to-1;
      const range=document.caretRangeFromPoint?.(e.clientX,e.clientY);
      if(block&&range&&block.contains(range.startContainer)){
        const prior=document.createRange();
        prior.selectNodeContents(block);
        prior.setEnd(range.startContainer,range.startOffset);
        const fragment=prior.cloneContents();
        const breaks=fragment.querySelectorAll('br').length;
        i=Math.min(to-1,i+(breaks||fragment.textContent.split('\n').length-1));
      }
      let col=lines[i].length;
      if(range?.startContainer.nodeType===3){
        const pos=lines[i].indexOf(range.startContainer.textContent);
        if(pos>=0)col=pos+range.startOffset;
      }
      activate(i,col);
    }}><RichText text={lines.slice(from,to).join('\n')} kernel={kernel} onNote={onNote} onResource={onResource} sourceLines/></div>;
  }
  const heading=value.match(/^(#{1,6})\s/)?.[1].length;
  return <article className="bn-live" tabIndex={0} aria-label="Markdown editável"
    onKeyDown={e=>{if(e.target===e.currentTarget&&e.key==='Enter')activate(lines.length-1,lines.at(-1).length);}}
    onMouseDown={e=>{if(area.current&&e.target!==area.current)e.preventDefault();}}
    onClick={e=>{if(e.target===e.currentTarget){if(area.current)area.current.blur();else activate(lines.length-1,lines.at(-1).length);}}}>
    {line===null&&!body&&<button onClick={()=>activate(0,0)}>Escreva aqui…</button>}
    {rendered(0,line===null?lines.length:line)}
    {line!==null&&<div className="bn-live-row" data-heading={heading}>
      <div aria-hidden="true">{value.split(/(\*\*[^*\n]+\*\*|\[\[[^\]\n]+\]\]|\[[^\]\n]+\]\([^)]+\)|\x60[^\x60]+\x60)/g).map((part,i)=>
        <span key={i} className={i%2?(part.startsWith('**')?'bn-live-bold':'bn-live-token'):undefined}>{part}</span>)}{value.endsWith('\n')?'\u200b':''}</div>
      <textarea ref={area} rows={1} aria-label="Conteúdo da nota" disabled={disabled} value={value}
        maxLength={Math.max(0,200000-body.length+value.length)}
        onSelect={e=>{last.current=[start+e.target.selectionStart,start+e.target.selectionEnd];}}
        onChange={e=>replace(start,end,e.target.value,start+e.target.selectionStart)}
        onKeyDown={key} onBlur={()=>setLine(null)}/>
    </div>}
    {line!==null&&!all&&rendered(line+1,lines.length)}
  </article>;
}

export default function WorkspaceNotes({kernel,active=false,saveToChat,chats=[],onChat,onFile,initialNoteId=null,onOpenTab,onDeleted,onDirtyChange,onContextChange}) {
  const [rows,setRows]=useState([]),[query,setQuery]=useState(''),[note,setNote]=useState(null);
  const [title,setTitle]=useState(''),[body,setBody]=useState(''),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);
  const [map,setMap]=useState(false),[confirm,setConfirm]=useState(null);
  const [linkTitle,setLinkTitle]=useState('');
  const serial=useRef(false), searchSerial=useRef(0);
  const insertRef=useRef(null);
  const [kind,setKind]=useState('note'),[linkOpen,toggleLinks]=useState(false);
  const [files,setFiles]=useState([]),[folderPath,setFolderPath]=useState('');
  const listRequest=useRef(0);
  async function listFiles(path){
    const version=++listRequest.current;
    try{
      const r=await kernel.call('code_editor',path?'list_dir':'list',path?{name:path}:{});
      if(version!==listRequest.current)return;
      if(!r?.ok||!Array.isArray(r.entries))throw Error();
      setFiles(r.entries);setFolderPath(path);setLinkTitle('');
    }catch{setStatus('Não foi possível listar os arquivos do projeto.');}
  }
  function insert(){
    let text;
    if(kind==='note')text='[['+linkTitle+']]';
    else{
      let url,caption;
      if(kind==='web'){
        try{
          const parsed=new URL(linkTitle);
          if(!['http:','https:'].includes(parsed.protocol))throw Error();
          url=parsed.href;caption=parsed.hostname;
        }catch{setStatus('Informe um endereço HTTP ou HTTPS válido.');return;}
      }else{
        url='https://brainnet-'+kind+'.invalid/'+encodeURIComponent(linkTitle);
        caption=kind==='chat'?chats.find(c=>c.id===linkTitle)?.title||'Conversa':linkTitle.split(/[\\/]/).at(-1);
      }
      text='['+caption.replace(/[\[\]\\\r\n]/g,' ')+'](<'+url+'>)';
    }
    insertRef.current?.(text);setLinkTitle('');toggleLinks(false);
  }
  async function follow(name){
    const match=s=>s.trim().toLowerCase()===name.trim().toLowerCase();
    let link=rows.find(row=>match(row.title))||note.links.find(row=>match(row.title));
    if(!link?.id){
      const r=await kernel.call('workspace_notes_list',name);
      link=r?.notes?.find(row=>match(row.title));
    }
    if(link?.id)onOpenTab?.(link.id,link.title);
    else setStatus('Nota não encontrada: '+name);
  }
  function resource(type,path){
    if(type==='chat'){
      if(chats.some(c=>c.id===path))onChat?.(path);
      else setStatus('Conversa indisponível.');
    }else if(path&&path.length<=512&&!/[:\\\x00-\x1f]/.test(path)&&path.split('/').every(p=>p&&p!=='.'&&p!=='..')){
      onFile?.(path);
    }else setStatus('Use um arquivo do projeto aberto no editor.');
  }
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
    toggleLinks(false);setLinkTitle("");setNote(n);setTitle(n.title);setBody(n.body);}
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
  useEffect(()=>{
    if(!active||!note||busy||map)return;
    function insert(e){
      if(!validVisual(e.detail)||!['diagram','bar_chart','line_chart','scene'].includes(e.detail.type))return;
      e.preventDefault();
      setFlows(old=>[...old,e.detail]);
      setStatus('Visual inserido no rascunho');
    }
    window.addEventListener('aios:insert_visual',insert);
    return ()=>window.removeEventListener('aios:insert_visual',insert);
  },[active,note,busy,map]);
  function renderFlows(){
    return flows.map((flow,i)=><NoteVisual onChat={saveToChat} key={(note.id||'draft')+'-'+flows.length+'-'+i} data={flow}
      onChange={busy?null:value=>setFlows(list=>list.map((v,j)=>i===j?value:v))}
      onRemove={()=>setFlows(list=>list.filter((_,j)=>j!==i))}/>);
  }
  const canSave=!busy&&!!title.trim()&&dirty&&flows.every(validVisual)&&encoded.length<=200000;
  return <div onKeyDown={e=>{
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){
      e.preventDefault();if(canSave)save();
    }
  }} className="bn-notes bn-tree" data-hidden={hidden} aria-label="Notas locais">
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
      <div className="bn-actions">{note.id&&<button onClick={()=>onOpenTab?.(note.id,note.title)}>Abrir em aba</button>}<button aria-expanded={linkOpen} onClick={()=>toggleLinks(!linkOpen)}>Link</button><button disabled={busy} onClick={()=>setFlows([...flows,{version:1,type:'diagram',title:'Fluxograma',nodes:[{id:'start',label:'Início',shape:'end',x:0,y:0}],edges:[]}])}>+ Diagrama</button>
      <button disabled={busy} onClick={()=>setFlows([...flows,{version:1,type:'bar_chart',title:'Gráfico',unit:'valor',data:[{label:'A',value:0},{label:'B',value:0}]}])}>+ Gráfico</button>
      <button onClick={save} disabled={!canSave}>Salvar</button><button disabled={busy||!dirty} onClick={()=>{if(note.id)load(note);else{setNote(null);setTitle('');setBody('');}setStatus('Edição descartada');}}>Descartar edição</button></div>
      {linkOpen&&<div className="bn-actions">
        <select className={field} aria-label="Tipo de link" value={kind} onChange={e=>{
          setKind(e.target.value);setLinkTitle('');if(e.target.value==='file')listFiles('');
        }}>
          <option value="note">Nota</option><option value="web">Site</option>
          <option value="chat">Conversa</option><option value="file">Arquivo do projeto</option>
        </select>
        {kind==='web'?<input className={field} aria-label="Endereço" placeholder="https://" value={linkTitle} onChange={e=>setLinkTitle(e.target.value)}/>:
          <select className={field} aria-label="Destino" value={linkTitle} onChange={e=>{
            const val=e.target.value;
            if(kind==='file'&&val.startsWith('folder:'))listFiles(val.slice(7));else setLinkTitle(val);
          }}>
            <option value="">Escolher destino</option>
            {kind==='note'&&rows.filter(r=>r.id!==note.id).map(r=><option key={r.id} value={r.title}>{r.title}</option>)}
            {kind==='chat'&&chats.map(c=><option key={c.id} value={c.id}>{c.title||'Conversa'}</option>)}
            {kind==='file'&&folderPath&&<option value={'folder:'+folderPath.split('/').slice(0,-1).join('/')}>↑ Voltar</option>}
            {kind==='file'&&files.map(f=><option key={f.path} value={(f.kind==='folder'?'folder:':'')+f.path}>{f.name}{f.kind==='folder'?'/':''}</option>)}
          </select>}
        <button disabled={busy||!linkTitle} onClick={insert}>Inserir</button>
      </div>}
      <LiveMarkdown key={(note.id||'new')+'-'+note.revision} body={body} change={setBody} disabled={busy}
        kernel={kernel} onNote={follow} onResource={resource} insertRef={insertRef}/>
      {!flows.every(validVisual)&&<small>Revise os campos do gráfico ou diagrama antes de salvar.</small>}
      {encoded.length>200000&&<small>Nota acima de 200.000 caracteres.</small>}
      {renderFlows()}
      <div className="bn-actions"><button disabled={!note.id||dirty||busy} onClick={()=>{window.dispatchEvent(new CustomEvent("aios:note_context",{detail:{title:note.title}}));}}>Conversar sobre nota salva</button></div>
      <small>O chat usa a versão salva.</small>
      {!!note.links.length&&<h3>Links</h3>}<div className="bn-actions">{note.links.map((l,i)=><button key={i} disabled={!l.id||busy} onClick={()=>onOpenTab?.(l.id,l.title)}>{l.title}{!l.id?' (não criada)':''}</button>)}</div>
      {!!note.backlinks.length&&<h3>Referências a esta nota</h3>}<div className="bn-actions">{note.backlinks.map(l=><button key={l.id} disabled={busy} onClick={()=>onOpenTab?.(l.id,l.title)}>{l.title}</button>)}</div></>:<p>Selecione uma nota ou <button disabled={!!initialNoteId} onClick={create}>+ Nova nota</button></p>}
    </section></div>;
}
