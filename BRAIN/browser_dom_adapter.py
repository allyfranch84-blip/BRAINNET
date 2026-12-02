"""Bounded, structured read-only DOM observation. Content is untrusted data.

Only explicitly authorized documents; no network, DOM mutation, forms,
credentials, arbitrary script API, LLM or persistent storage.
"""
import json
import unicodedata
from internal_browser import public_initial_url

VERSION="2.1"
MAX_TEXT=120000
MAX_BLOCKS=300
MAX_LINKS=80
BLOCK_SIZE=2000
PAGE_SIZE=6
MAX_RAW=2000000

READ_SCRIPT=r"""(()=>{
 const result={url:location.href,title:document.title.slice(0,220),blocks:[],links:[],truncated:false,
               coverage:{scope:'top_document_open_shadow',nodes_scanned:0,frames_skipped:0,visual_regions:0,text_limit:false,link_limit:false}};
 const root=document.body||document.documentElement;
 if(!root)return result;
 const excluded='script,style,noscript,template,nav,form,button,input,textarea,select,[hidden],[aria-hidden=true],[contenteditable=true]';
 const semantic='h1,h2,h3,h4,h5,h6,p,li,pre,blockquote,dt,dd,td,th,figcaption';
 let size=0,section='Introdução',owner=null,buffer='',kind='text',stopped=false;
 const seenLinks=new Set();
 function flush(){
   let text=kind==='code'?buffer.trim():buffer.replace(/\s+/g,' ').trim();
   buffer='';
   if(!text)return;
   if(kind==='heading')section=text.slice(0,160);
   while(text.length){
     if(size>=120000||result.blocks.length>=300){
       result.truncated=true;result.coverage.text_limit=true;stopped=true;return;
     }
     let part=text.slice(0,Math.min(2000,120000-size));
     if(/[\uD800-\uDBFF]$/.test(part)&&part.length<text.length)part=part.slice(0,-1);
     if(!part){result.truncated=true;result.coverage.text_limit=true;stopped=true;return;}
     result.blocks.push({section,kind,text:part});size+=part.length;text=text.slice(part.length);
   }
 }
 function add(text,block,role){
   if(owner!==block||kind!==role){flush();owner=block;kind=role;}
   if(stopped)return;
   // Preserve spaces across inline elements; bound individual text nodes as well.
   const remaining=Math.max(0,120000-size-buffer.length);
   if(text.length>remaining){buffer+=text.slice(0,remaining);flush();result.truncated=true;result.coverage.text_limit=true;stopped=true;return;}
   buffer+=text;
 }
 function walk(node,block,role,depth){
   if(stopped)return;
   if(++result.coverage.nodes_scanned>40000||depth>100){result.truncated=true;stopped=true;return;}
   if(node.nodeType===Node.TEXT_NODE){
     if(node.nodeValue&&node.nodeValue.trim()){
       const range=document.createRange();range.selectNodeContents(node);
       if(range.getClientRects().length)add(node.nodeValue,block,role);
     }else if(owner===block&&buffer)add(' ',block,role);
     return;
   }
   if(node.nodeType!==Node.ELEMENT_NODE&&node.nodeType!==Node.DOCUMENT_FRAGMENT_NODE)return;
   if(node.nodeType===Node.ELEMENT_NODE){
     if(node.matches(excluded)||node.isContentEditable)return;
     const style=getComputedStyle(node);
     if(style.display==='none'||style.visibility==='hidden'||style.visibility==='collapse'||style.contentVisibility==='hidden'||style.opacity==='0')return;
     const tag=node.tagName.toUpperCase();
     if(tag==='IFRAME'||tag==='FRAME'){result.coverage.frames_skipped++;return;}
     if(['IMG','CANVAS','SVG','VIDEO','OBJECT','EMBED'].includes(tag)){
       result.coverage.visual_regions++;return;
     }
     if(tag==='BR'){if(buffer)add('\n',block,role);return;}
     if(node.matches(semantic)||!['inline','contents','inline-block','inline-flex','inline-grid'].includes(style.display)){
       block=node;
       role=/^H[1-6]$/.test(tag)||node.getAttribute('role')==='heading'?'heading':tag==='PRE'?'code':/^(TD|TH)$/.test(tag)?'cell':'text';
     }
     if(tag==='A'&&node.href?.startsWith('https://')&&node.href.length<=2048&&!seenLinks.has(node.href)){
       const title=(node.innerText||'').trim().slice(0,120);
       if(title){
         if(result.links.length<80){result.links.push({title,url:node.href});seenLinks.add(node.href);}
         else result.coverage.link_limit=true;
       }
     }
     if(tag==='SLOT'){
       const assigned=node.assignedNodes({flatten:true});
       if(assigned.length){for(const child of assigned){walk(child,block,role,depth+1);if(stopped)break;}return;}
     }
     if(node.shadowRoot){walk(node.shadowRoot,block,role,depth+1);return;}
   }
   for(let child=node.firstChild;child&&!stopped;child=child.nextSibling)walk(child,block,role,depth+1);
   if(owner===block&&node===block)flush();
 }
 walk(root,root,'text',0);flush();
 if(result.coverage.link_limit)result.truncated=true;
 return result;
})()"""

def _fold(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c))

def parse_observation(raw,expected_url):
    if not isinstance(raw,str) or len(raw)>MAX_RAW:
        raise ValueError('Resposta DOM inválida ou acima do limite.')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('url')!=expected_url:
        raise ValueError('Documento mudou durante a leitura.')
    public_initial_url(expected_url)
    title=data.get('title')
    if not isinstance(title,str):
        raise ValueError('Título DOM inválido.')
    source=data.get('blocks')
    legacy=source is None
    if legacy:
        old=data.get('text_excerpt')
        if not isinstance(old,str):raise ValueError('Conteúdo DOM inválido.')
        source=[{'section':'Introdução','kind':'text','text':old[i:i+BLOCK_SIZE]} for i in range(0,min(len(old),3000),BLOCK_SIZE)]
    if not isinstance(source,list):raise ValueError('Blocos DOM inválidos.')
    blocks=[];size=0;truncated=data.get('truncated') is True or legacy or len(source)>MAX_BLOCKS
    for row in source[:MAX_BLOCKS]:
        if not isinstance(row,dict) or not isinstance(row.get('text'),str) or not isinstance(row.get('section'),str) or row.get('kind') not in ('heading','text','code','cell'):
            raise ValueError('Bloco DOM inválido.')
        text=row['text'][:min(BLOCK_SIZE,MAX_TEXT-size)]
        if len(text)<len(row['text']):truncated=True
        if not text:
            if row['text']:truncated=True
            continue
        blocks.append({'id':len(blocks)+1,'section':row['section'][:160],'kind':row['kind'],'text':text})
        size+=len(text)
    links=[]
    source_links=data.get('links')
    if isinstance(source_links,list):
        if len(source_links)>MAX_LINKS:truncated=True
        for item in source_links[:MAX_LINKS]:
            if not isinstance(item,dict) or not isinstance(item.get('title'),str):continue
            try:url=public_initial_url(item.get('url'))
            except ValueError:continue
            links.append({'title':item['title'][:120],'url':url})
    sections=list(dict.fromkeys(b['section'] for b in blocks))
    source_coverage=data.get('coverage') if isinstance(data.get('coverage'),dict) else {}
    coverage={'scope':'top_document_open_shadow' if source_coverage.get('scope')=='top_document_open_shadow' else 'legacy_or_unknown'}
    for key in ('nodes_scanned','frames_skipped','visual_regions'):
        v=source_coverage.get(key)
        coverage[key]=v if type(v) is int and 0<=v<=40001 else None
    for key in ('text_limit','link_limit'):coverage[key]=source_coverage.get(key) is True
    return {'status':'OBSERVED' if blocks or links else 'EMPTY',
            'url':expected_url,'title':title[:220],
            'text_excerpt':'\n\n'.join(b['text'] for b in blocks)[:3000],
            'blocks':blocks,'sections':sections,'links':links,
            'char_count':size,'truncated':truncated,'coverage':coverage,'adapter_version':VERSION}

def observation_summary(observation):
    if observation is None:return None
    result={k:v for k,v in observation.items() if k not in ('blocks','links','sections','text_excerpt')}
    result.update(block_count=len(observation.get('blocks',[])),link_count=len(observation.get('links',[])),
                  section_count=len(observation.get('sections',[])))
    return result

def observation_page(observation,query='',section='',page=0):
    if observation.get('status')!='OBSERVED':raise ValueError('Nenhuma observação disponível.')
    if not isinstance(query,str) or len(query)>120 or not isinstance(section,str) or len(section)>160 or type(page) is not int or not 0<=page<=MAX_BLOCKS:
        raise ValueError('Filtro inválido.')
    q=_fold(query.strip())
    rows=[b for b in observation['blocks'] if (not section or section==b['section']) and (not q or q in _fold(b['text']))]
    pages=max(1,(len(rows)+PAGE_SIZE-1)//PAGE_SIZE)
    page=min(page,pages-1)
    return {'blocks':rows[page*PAGE_SIZE:(page+1)*PAGE_SIZE],'matches':len(rows),'page':page,'pages':pages,
            'sections':observation['sections'],'observation_id':observation.get('observation_id')}


def document_evidence(observation,query='',page=0):
    """Bounded data only; caller must verify document identity and consent."""
    result=observation_page(observation,query=query,page=page)
    return {'status':'OBSERVED' if result['matches'] else 'NOT_FOUND_IN_OBSERVATION',
            'title':observation['title'],'url':observation['url'],
            'observation_id':observation.get('observation_id'),
            'blocks':result['blocks'],'matches':result['matches'],'page':result['page'],'pages':result['pages'],
            'truncated':observation['truncated'],'coverage':observation.get('coverage',{}),
            'char_count':observation['char_count'],'source':'DOM_SNAPSHOT'}
