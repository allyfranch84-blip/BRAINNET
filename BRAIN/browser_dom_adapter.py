"""Bounded, structured read-only DOM observation. Content is untrusted data.

Only explicitly authorized documents; no network, DOM mutation, forms,
credentials, arbitrary script API, LLM or persistent storage.
"""
import json
import unicodedata
from internal_browser import public_initial_url

VERSION="2.0"
MAX_TEXT=120000
MAX_BLOCKS=300
MAX_LINKS=80
BLOCK_SIZE=2000
PAGE_SIZE=6
MAX_RAW=2000000

READ_SCRIPT=r"""(()=>{
 const root=document.querySelector('main,article,[role=main]')||document.body;
 const result={url:location.href,title:document.title.slice(0,220),blocks:[],links:[],truncated:false};
 if(!root)return result;
 const excluded='nav,header,footer,aside,form,button,input,textarea,select,[hidden],[aria-hidden=true],[contenteditable=true]';
 const selector='h1,h2,h3,h4,h5,h6,p,li,pre,blockquote,dt,dd,td,th';
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
 let e,scanned=0,size=0,section='Introdução';
 while((e=walker.nextNode())){
   if(++scanned>25000){result.truncated=true;break;}
   if(e.closest(excluded)||!e.matches(selector)||!e.getClientRects().length)continue;
   const heading=/^H[1-6]$/.test(e.tagName);
   if(!heading&&e.querySelector(selector))continue;
   const raw=(e.innerText||'').trim();
   if(!raw)continue;
   if(heading)section=raw.slice(0,160);
   const kind=heading?'heading':e.tagName==='PRE'?'code':/^(TD|TH)$/.test(e.tagName)?'cell':'text';
   let offset=0;
   while(offset<raw.length){
     if(size>=120000||result.blocks.length>=300){result.truncated=true;break;}
     let part=raw.slice(offset,offset+Math.min(2000,120000-size));
     // Keep surrogate pairs intact at split boundaries.
     if(/[\uD800-\uDBFF]$/.test(part)&&offset+part.length<raw.length)part=part.slice(0,-1);
     if(!part){result.truncated=true;break;}
     result.blocks.push({section,kind,text:part});size+=part.length;offset+=part.length;
   }
   if(offset<raw.length)break;
 }
 let checked=0;
 for(const link of root.querySelectorAll('a[href]')){
   if(++checked>10000||result.links.length>=80){result.truncated=true;break;}
   if(link.closest(excluded)||!link.getClientRects().length)continue;
   const title=(link.innerText||'').trim().slice(0,120);
   if(title&&link.href.startsWith('https://')&&link.href.length<=2048)result.links.push({title,url:link.href});
 }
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
    return {'status':'OBSERVED' if blocks or links else 'EMPTY',
            'url':expected_url,'title':title[:220],
            'text_excerpt':'\n\n'.join(b['text'] for b in blocks)[:3000],
            'blocks':blocks,'sections':sections,'links':links,
            'char_count':size,'truncated':truncated,'adapter_version':VERSION}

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
