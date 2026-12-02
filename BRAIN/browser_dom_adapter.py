"""Read-only replacement for the EXTRACT capability of the legacy extension.

No local HTTP bridge, BCP send, input values, arbitrary script or actuators.
Explicit observation of an authorized public document; not proof of truth.
"""
import json
from internal_browser import public_initial_url

VERSION="1.0"
# Bounded output, no user data input, no network or DOM mutation.
READ_SCRIPT=r"""(()=>{const root=document.querySelector('main,article,[role=main]')||document.body;
if(!root)return {url:location.href,title:document.title,text_excerpt:'',links:[]};
const parts=[];let size=0;
for(const e of root.querySelectorAll('h1,h2,h3,p,li')){
 if(e.closest('nav,header,footer,aside,form,[hidden],[aria-hidden=true],[contenteditable=true]')||!e.getClientRects().length)continue;
 const s=(e.innerText||'').trim().slice(0,1200);if(!s)continue;
 parts.push(s);size+=s.length;if(size>=3000||parts.length>=60)break;
}
const links=[];for(const a of root.querySelectorAll('a[href]')){
 if(links.length>=15)break;if(!a.getClientRects().length)continue;
 const title=(a.innerText||'').trim().slice(0,120);if(title&&a.href.startsWith('https://'))links.push({title,url:a.href.slice(0,2048)});
}
return {url:location.href,title:document.title.slice(0,220),text_excerpt:parts.join('\n\n').slice(0,3000),links};})()"""

def parse_observation(raw,expected_url):
    if not isinstance(raw,str) or len(raw)>70000:
        raise ValueError('Resposta DOM inválida.')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('url')!=expected_url:
        raise ValueError('Documento mudou durante a leitura.')
    public_initial_url(expected_url)
    title,text=data.get('title'),data.get('text_excerpt')
    if not isinstance(title,str) or not isinstance(text,str):
        raise ValueError('Conteúdo DOM inválido.')
    links=[]
    for item in (data.get('links') if isinstance(data.get('links'),list) else [])[:15]:
        if not isinstance(item,dict) or not isinstance(item.get('title'),str):continue
        try:url=public_initial_url(item.get('url'))
        except ValueError:continue
        links.append({'title':item['title'][:120],'url':url})
    return {'status':'OBSERVED' if text.strip() or links else 'EMPTY',
            'url':expected_url,'title':title[:220],'text_excerpt':text[:3000],
            'links':links,'adapter_version':VERSION}
