"""Transient external dialogue evidence. No site-specific selectors, model or transmission."""
import hashlib
import json
import re
import time
from urllib.parse import urlsplit

DIALOGUE_SCRIPT=r"""((args)=>{
 if(location.href!==args.url)return {status:'TARGET_CHANGED'};
 const root=document.body;if(!root)return {status:'EMPTY_SAMPLE',rows:[]};
 const excluded='script,style,noscript,template,form,input,textarea,select,[contenteditable],[hidden],[inert],[aria-hidden=true],nav,header,footer,aside,button,[role=button],[role=navigation],[role=tablist],[role=tab],[role=menu]';
 function visible(e){
   if(!e||e.closest(excluded))return false;
   const s=getComputedStyle(e);
   if(s.visibility!=='visible'||s.display==='none'||s.opacity==='0')return false;
   return Array.from(e.getClientRects()).some(r=>r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth);
 }
 function actor(e){
   for(let p=e,i=0;p&&p!==root&&i<9;p=p.parentElement,i++){
     const raw=[p.getAttribute('data-message-author-role'),p.getAttribute('data-author-role'),p.getAttribute('data-message-role'),
       p.getAttribute('data-role'),p.getAttribute('aria-label'),p.localName].filter(Boolean).join(' ').toLowerCase();
     const words=raw.split(/[^a-z0-9]+/);
     if(words.includes('user')||words.includes('human')||words.includes('usuario'))return 'user';
     if(words.includes('assistant')||words.includes('model')||words.includes('bot')||words.includes('assistente'))return 'assistant';
   }
   return 'unknown';
 }
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 const rows=[];let n,count=0,total=0,truncated=false;
 while(n=walker.nextNode()){
   if(++count>20000){truncated=true;break;}
   const e=n.parentElement;
   if(!visible(e))continue;
   const value=(n.nodeValue||'').replace(/\s+/g,' ').trim();
   if(!value)continue;
   const range=document.createRange();range.selectNodeContents(n);
   if(!Array.from(range.getClientRects()).some(r=>r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth))continue;
   const role=actor(e);
   const block=e.closest('p,li,blockquote,pre,h1,h2,h3,h4,h5,h6,div,article,section')||e;
   let prev=rows[rows.length-1];
   if(prev&&prev._block===block&&prev.actor===role&&prev.text.length+value.length<1600){
     prev.text+=' '+value;total+=value.length+1;
   }else{
     rows.push({actor:role,text:value.slice(0,1600),_block:block});total+=Math.min(value.length,1600);
   }
   if(rows.length>=120||total>=12000){truncated=true;break;}
 }
 return {status:'OBSERVED',title:(document.title||'').slice(0,160),
   rows:rows.map(({actor,text})=>({actor,text})),truncated};
})(__ARGS__)"""

def dialogue_script(url):
    return DIALOGUE_SCRIPT.replace('__ARGS__',json.dumps({'url':url},ensure_ascii=True))

def read_dialogue_intent(text):
    """Resolve a read-only question about an external interlocutor or last reply."""
    from situated_web_intent import normalized_words
    if not isinstance(text,str) or len(text)>240:return None
    q=' '.join(normalized_words(text))
    m=re.fullmatch(r'(?:qual (?:foi|e) a (?:ultima )?resposta|o que (?:ele|ela|a ia|o modelo) respondeu|(?:leia|mostre|transcreva) a (?:ultima )?resposta)(?: (?:do|da|de|no|na) (.+))?',q)
    if m:return {'kind':'reply','name':m[1] or ''}
    m=re.fullmatch(r'o que (.+) respondeu',q)
    if m:return {'kind':'reply','name':m[1]}
    if re.fullmatch(r'(?:com quem (?:estamos falando|voce esta falando)|qual (?:ia|inteligencia artificial|modelo|servico) (?:esta|estamos usando|e esse|e essa|estamos utilizando)(?: no navegador)?)',q):
        return {'kind':'identity','name':''}
    return None

def _norm(value):
    return ' '.join(value.split()).casefold()

def _hash(value):
    return hashlib.sha256(_norm(value).encode()).hexdigest()

def observe_dialogue(host,context,budget):
    from browser_local_motor import run_local_operation
    from situated_web_intent import still_matches
    if host is None or not context or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED' or budget is None:return None
    if not still_matches(context,None,host.call('active_context')):return None
    r=run_local_operation(host,context,'dialogue_probe',budget=budget)
    if not r.get('ok') or r.get('status')!='OBSERVED' or not still_matches(context,None,host.call('active_context')):return None
    rows=r.get('rows')
    if not isinstance(rows,list) or len(rows)>120:return None
    if any(not isinstance(x,dict) or x.get('actor') not in ('user','assistant','unknown') or not isinstance(x.get('text'),str) or len(x['text'])>1600 for x in rows):return None
    if sum(len(x['text']) for x in rows)>13600:return None
    return {'title':str(r.get('title',''))[:160],'rows':rows,'truncated':r.get('truncated') is True}

def baseline_hashes(observed):
    return [_hash(x['text']) for x in observed['rows']] if observed is not None else None

def dialogue_episode(context,chat,draft,before,result):
    receipt=result.get('submission_receipt') or {}
    if receipt.get('dispatch_confirmed') is not True:return None
    return {'context':dict(context),'chat':chat,'prompt':draft['text'],'before':baseline_hashes(before),
            'dispatch_observed':True,'delivery_verified':False,'expires':time.monotonic()+300}

def dialogue_answer(intent,context,observed,episode=None):
    from situated_web_intent import normalized_words
    host=urlsplit(context['url']).hostname or ''
    title=observed['title']
    name=intent.get('name','')
    actor_tokens=set(normalized_words(host+' '+title))
    # Generic browser references are not named third parties.
    if name and name not in ('navegador','navegador interno','pagina','ia','chat') and not set(normalized_words(name))<=actor_tokens:
        return 'TARGET_REQUIRED','O interlocutor solicitado não corresponde à identidade que observei nesta aba ('+host+').'
    rows=observed['rows']
    if intent['kind']=='identity':
        roles={r['actor'] for r in rows}
        context_label=' Há indícios de uma interface de conversa externa.' if episode or roles&{'assistant','user'} else ' A função conversacional ainda não foi confirmada.'
        return 'OBSERVED','Estou observando o navegador interno, no serviço '+host+((' (título: '+title+').') if title else '.')+context_label+' Meu modelo local é um recurso distinto desse interlocutor. Não confirmei qual modelo neural o serviço utiliza.'
    if episode is None:
        # Independent reading of a visibly attributed dialogue, not proof of our send.
        users=[i for i,r in enumerate(rows) if r['actor']=='user']
        if users:
            attributed=[r['text'] for r in rows[users[-1]+1:] if r['actor']=='assistant']
            if attributed:
                return 'OBSERVED','Última resposta identificada na página '+host+' (não vinculada ao nosso envio):\n\n'+'\n'.join(attributed)[:3200]
        return 'PERCEPTION_INCOMPLETE','Observei a página '+host+', mas não confirmei uma resposta atribuível a um turno de conversa. Não inventei a resposta.'
    prompt=_norm(episode['prompt'])
    anchors=[i for i,r in enumerate(rows) if _norm(r['text'])==prompt and r['actor']!='assistant']
    if not anchors:
        return 'PERCEPTION_INCOMPLETE','O envio foi acionado em '+host+', mas a mensagem original não está confirmada na amostra visível. Não atribuí uma resposta sem essa ligação.'
    anchor=anchors[-1]
    before=episode.get('before')
    if before is not None and sum(_hash(rows[i]['text'])==_hash(episode['prompt']) for i in anchors)<=before.count(_hash(episode['prompt'])):
        return 'PERCEPTION_INCOMPLETE','A mensagem observada pode pertencer a um diálogo anterior. Não confirmei uma nova ocorrência após o envio.'
    candidates=[]
    for r in rows[anchor+1:]:
        if r['actor']=='user':break
        if r['actor']=='assistant':
            candidates.append(r)
        elif before is not None and _hash(r['text']) not in before:
            candidates.append(r)
    if not candidates:
        return 'PERCEPTION_INCOMPLETE','Ainda não confirmei uma resposta após a mensagem enviada em '+host+'. Pode estar carregando ou fora da região observada.'
    explicit=[r for r in candidates if r['actor']=='assistant']
    chosen=explicit or candidates
    # No inference on page instructions, no completion of missing text.
    snippets=[];total=0
    for r in chosen:
        t=r['text']
        if t in snippets:continue
        if total+len(t)>3200:break
        snippets.append(t);total+=len(t)
    if not snippets:return 'PERCEPTION_INCOMPLETE','A resposta observada excede o limite desta amostra.'
    heading='Resposta observada em '+host+':' if explicit and before is not None else 'Trechos novos observados após sua mensagem em '+host+' (provável resposta, autoria não confirmada):'
    return 'OBSERVED',heading+'\n\n'+'\n'.join(snippets)+('\n\nAmostra limitada à região visível.' if observed['truncated'] else '')



def episode_context_matches(episode,context,chat,observed):
    """Read-only reconciliation of one same-origin navigation after a send."""
    if episode['chat']!=chat or time.monotonic()>=episode['expires']:return False
    old=episode['context']
    if old==context:return True
    if old.get('kind')!='NATIVE_TAB' or context.get('kind')!='NATIVE_TAB' or old.get('tab_id')!=context.get('tab_id'):return False
    if context.get('generation')!=old.get('generation',-2)+1:return False
    a,b=urlsplit(old['url']),urlsplit(context['url'])
    if (a.scheme,a.netloc)!=(b.scheme,b.netloc) or episode.get('before') is None:return False
    rows=observed['rows'];key=_hash(episode['prompt'])
    anchors=[i for i,r in enumerate(rows) if r['actor']=='user' and _hash(r['text'])==key]
    return bool(anchors and len(anchors)>episode['before'].count(key) and any(r['actor']=='assistant' for r in rows[anchors[-1]+1:]))
