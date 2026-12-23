"""Native browser-local, bounded search and cursor operations.

Only fixed scripts and CDP mouseMoved are used. No OS pointer, arbitrary JS
from the model, global keyboard events, credentials, or background actions.
The page is untrusted; DOM evidence and a CDP acknowledgement are not proof
of pixel visibility or of successful search results.
"""
import json
import re
import time
import unicodedata
from urllib.parse import urlsplit, urlunsplit, urlencode, parse_qsl
from internal_browser import public_initial_url


def cursor_intent(text):
    if not isinstance(text,str) or len(text)>200:return None
    s=' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold())
                       if not unicodedata.combining(c)).split()).rstrip('?.!')
    m=re.fullmatch(r'(?:mova|mover|movimente|desloque)\s+(?:(?:o )?(?:seu proprio|proprio|seu)\s+(?:mouse|cursor)|(?:o )?(?:seu )?(?:mouse|cursor)\s+(?:proprio|virtual|interno|da brainnet))(?:\s+(?:em qualquer direcao|para (?:a )?(direita|esquerda|cima|baixo)))?(?:\s+no navegador(?: interno)?)?',s)
    return (m[1] or 'any') if m else None


def scope_matches(engine,url):
    if not engine:return True
    try:host=urlsplit(public_initial_url(url)).hostname
    except (ValueError,TypeError):return False
    engine=engine.casefold().removeprefix('www.')
    host=host.removeprefix('www.')
    if engine=='google':return host in ('google.com','google.com.br')
    if engine=='duckduckgo':return host=='duckduckgo.com'
    if engine=='youtube':return host in ('youtube.com','m.youtube.com')
    if '.' in engine:return host==engine
    # For an unknown name, only a matching domain label establishes scope;
    # a substring in an unrelated domain is not sufficient.
    return host.split('.')[0]==engine


def _origin(url):
    p=urlsplit(public_initial_url(url))
    return p.scheme,p.hostname


def observed_search_url(page,probe,query):
    """Use only a fresh, same-origin, observed GET action and field name."""
    if not isinstance(query,str) or not 1<=len(query)<=1600 or any(ord(c)<32 for c in query):
        raise ValueError('Consulta inválida.')
    if not isinstance(probe,dict) or probe.get('method')!='GET_ROUTE':return None
    field=probe.get('field')
    if not isinstance(field,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',field):return None
    try:
        target=public_initial_url(probe.get('action'))
        if _origin(page)!=_origin(target):return None
        p=urlsplit(target)
        # Do not replay hidden fields, session data or a page-supplied query.
        if p.query or p.fragment:return None
        return public_initial_url(urlunsplit((p.scheme,p.netloc,p.path,urlencode({field:query}),'')))
    except (ValueError,TypeError):return None


# Discover by visible, semantic affordances; no selectors for specific sites.
# No existing input values, cookies or other form fields are returned.
SEARCH_SCRIPT=r"""((args)=>{
 const result=(status,extra={})=>({status,...extra});
 if(location.href!==args.url)return result('TARGET_CHANGED');
 const norm=s=>(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
 const label=e=>norm([e.getAttribute('aria-label'),e.getAttribute('placeholder'),e.getAttribute('title')].filter(Boolean).join(' '));
 const cue=s=>/(?:^|[\s_-])(?:search|pesquis(?:a|ar)|busc(?:a|ar)|rechercher|buscar|suche)(?:$|[\s_-])/.test(s);
 function box(e){
   const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(r.width<12||r.height<10||r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight||
      s.display==='none'||s.visibility!=='visible'||s.opacity==='0'||e.closest('[hidden],[inert],[aria-hidden=true]'))return null;
   const x=(r.left+r.right)/2,y=(r.top+r.bottom)/2,hit=document.elementFromPoint(x,y);
   if(!hit||!(hit===e||e.contains(hit)))return null;
   return [Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)];
 }
 const candidates=[];
 for(const e of Array.from(document.querySelectorAll('input,textarea')).slice(0,500)){
   if(e.disabled||e.readOnly||e.closest('[contenteditable=true]'))continue;
   const type=(e.getAttribute('type')||'text').toLowerCase();
   if(!['text','search'].includes(type)&&e.tagName!=='TEXTAREA')continue;
   if(e.getAttribute('autocomplete')?.match(/password|username|email|cc-/i))continue;
   const name=e.getAttribute('name')||'',role=e.getAttribute('role')||'';
   const semantic=type==='search'||role==='searchbox'||cue(label(e))||
      /^(q|query|search|search_query|search_term|keyword|keywords)$/i.test(name)||
      !!e.closest('[role=search]');
   const rect=semantic?box(e):null;
   if(!rect)continue;
   const form=e.form;
   let method='NONE',action='',button=null;
   if(form){
     const a=new URL(form.getAttribute('action')||location.href,location.href);
     if((form.getAttribute('method')||'get').toLowerCase()==='get'&&a.origin===location.origin&&
        a.protocol==='https:'&&!a.search&&!a.hash&&/^[A-Za-z0-9_-]{1,64}$/.test(name)){
       method='GET_ROUTE';action=a.href;
     }
   }
   // Search controls implemented by a custom UI may not expose a GET form.
   // Find a unique explicitly labeled submit control in the nearest container.
   if(method==='NONE'&&(!form||(form.getAttribute('method')||'get').toLowerCase()==='get')){
     let parent=e.parentElement;
     for(let i=0;parent&&i<6&&parent!==document.body;i++,parent=parent.parentElement){
       const possible=Array.from(parent.querySelectorAll('button,[role=button],input[type=submit]')).slice(0,50)
          .filter(b=>!b.disabled&&b.getAttribute('aria-disabled')!=='true'&&
             cue(norm(label(b)+' '+(b.textContent||'').slice(0,80)))&&box(b));
       if(possible.length===1){
         // For a real form, never submit a POST or cross-origin form.
         const f=possible[0].form||form;
         if(f){
           const a=new URL(possible[0].getAttribute('formaction')||f.getAttribute('action')||location.href,location.href);
           if(a.origin!==location.origin||(possible[0].getAttribute('formmethod')||f.getAttribute('method')||'get').toLowerCase()!=='get')break;
         }
         button=possible[0];method='DOM_SEARCH_BUTTON';break;
       }
       if(possible.length>1)break;
     }
   }
   candidates.push({e,button,method,action,field:name,rect,
      signature:JSON.stringify([type,name,role,label(e).slice(0,120),rect,method,action,button?box(button):null])});
 }
 if(candidates.length!==1)return result(candidates.length?'AMBIGUOUS_SEARCH':'NO_SEARCH_FIELD');
 const c=candidates[0];
 if(c.method==='NONE')return result('NO_SAFE_SUBMIT');
 if(args.mode==='probe')return result('OBSERVED',{method:c.method,action:c.action,field:c.field,rect:c.rect,signature:c.signature});
 if(args.mode!=='submit'||args.signature!==c.signature||c.method!=='DOM_SEARCH_BUTTON'||!c.button)
    return result('TARGET_CHANGED');
 if(typeof args.query!=='string'||args.query.length>1600||!args.query.trim())return result('INVALID_QUERY');
 // Local DOM input only: no OS focus/keyboard. Native setter and input event
 // permit controlled inputs to update; revalidate before activating the button.
 const proto=c.e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
 const setter=Object.getOwnPropertyDescriptor(proto,'value')?.set;
 if(!setter)return result('NO_SAFE_SUBMIT');
 setter.call(c.e,args.query);
 c.e.dispatchEvent(new Event('input',{bubbles:true}));
 if(!c.e.isConnected||c.e.value!==args.query||!c.button.isConnected||!box(c.button))
    return result('INPUT_UNCONFIRMED');
 c.button.click();
 return result('SUBMIT_REQUESTED');
})(__ARGS__)"""

VIEWPORT_SCRIPT=r"""(()=>{
 const e=document.getElementById('__brainnet_local_cursor_v1');
 let previous=null;
 if(e&&e.dataset.brainnetCursor==='1'){
   const r=e.getBoundingClientRect(),x=Math.round((r.left+r.right)/2),y=Math.round((r.top+r.bottom)/2);
   if(r.width>0&&r.height>0&&x>=0&&x<innerWidth&&y>=0&&y<innerHeight)
      previous={x,y,width:innerWidth,height:innerHeight};
 }
 return {status:'OBSERVED',width:innerWidth,height:innerHeight,url:location.href,previous};
})()"""

MARKER_SCRIPT=r"""((args)=>{
 if(location.href!==args.url||innerWidth!==args.width||innerHeight!==args.height)return {status:'TARGET_CHANGED'};
 const id='__brainnet_local_cursor_v1';
 let e=document.getElementById(id);
 if(e&&e.dataset.brainnetCursor!=='1')return {status:'MARKER_UNAVAILABLE'};
 if(!e){
   e=document.createElement('div');e.id=id;e.dataset.brainnetCursor='1';
   e.setAttribute('aria-hidden','true');e.textContent='';
   (document.documentElement||document.body).appendChild(e);
 }
 e.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important;pointer-events:none!important;width:14px!important;height:14px!important;display:block!important;border-radius:50%!important;box-sizing:border-box!important;background:radial-gradient(circle at 35% 30%,#e0faff,#38bdf8 38%,#2563eb 90%)!important;border:1px solid rgba(255,255,255,.8)!important;box-shadow:0 0 9px rgba(56,189,248,.6)!important;transition:opacity 180ms ease!important;opacity:1!important;transform:translate(-50%,-50%)!important;left:'+args.x+'px!important;top:'+args.y+'px!important;';
 // Preserve marker geometry after fading. No continuous rendering loop.
 clearTimeout(e.__brainnetFade);clearTimeout(e.__brainnetHide);
 e.__brainnetFade=setTimeout(()=>e.style.setProperty('opacity','0.55','important'),8000);
 e.__brainnetHide=setTimeout(()=>e.style.setProperty('opacity','0','important'),20000);
 const r=e.getBoundingClientRect();
 const x=Math.round((r.left+r.right)/2),y=Math.round((r.top+r.bottom)/2);
 return {status:Math.abs(x-args.x)<=2&&Math.abs(y-args.y)<=2?'MARKER_POSITION_OBSERVED':'MARKER_UNCONFIRMED',x,y};
})(__ARGS__)"""


def script_for(mode,url,data):
    if mode=='dialogue_probe':
        from browser_dialogue_context import dialogue_script
        return dialogue_script(url)
    if mode=='link_probe':
        from browser_link_grounding import LINK_SCRIPT
        region=data.get('region')
        if region is not None and (not isinstance(region,list) or len(region)!=4 or any(type(x) is not int or not 0<=x<=1000 for x in region) or region[0]>=region[2] or region[1]>=region[3]):
            raise ValueError('Região focal inválida.')
        return LINK_SCRIPT.replace('__ARGS__',json.dumps({'url':url,'results_only':data.get('results_only') is True,'region':region},ensure_ascii=True))
    if mode=='search_probe':return SEARCH_SCRIPT.replace('__ARGS__',json.dumps({'mode':'probe','url':url},ensure_ascii=True))
    if mode=='search_submit':
        query=data.get('query');sig=data.get('signature')
        if not isinstance(query,str) or not 1<=len(query)<=1600 or any(ord(c)<32 for c in query) or not isinstance(sig,str) or len(sig)>1800:
            raise ValueError('Pesquisa não fundamentada.')
        return SEARCH_SCRIPT.replace('__ARGS__',json.dumps({'mode':'submit','url':url,'query':query,'signature':sig},ensure_ascii=True))
    if mode=='viewport':return VIEWPORT_SCRIPT
    if mode in ('field_probe','field_hit','field_active','field_write','field_verify','field_submit','field_enter','field_submit_verify'):
        from browser_composer_goal import field_script,valid_composition_text
        if mode in ('field_write','field_verify','field_submit','field_enter','field_submit_verify'):
            if not valid_composition_text(data.get('text')) or not isinstance(data.get('field'),dict):
                raise ValueError('Texto ou campo não fundamentado.')
        return field_script(mode,url,data)
    if mode=='link_hit':
        # Fresh hit-test at the motor point. No page-provided script or selector.
        x,y,href=data.get('x'),data.get('y'),data.get('href')
        if type(x) is not int or type(y) is not int:raise ValueError('Ponto inválido.')
        public_initial_url(href)
        args=json.dumps({'url':url,'x':x,'y':y,'href':href,'allow_expected_popup':data.get('allow_expected_popup') is True,'expected_sponsored':data.get('expected_sponsored') is True},ensure_ascii=True)
        return r"""((args)=>{
          const receipt=__VIEWPORT__;
          const v=window.visualViewport;
          const hit=document.elementFromPoint(args.x,args.y);
          const a=hit?.closest('a[href]');
          receipt.link_match=!!(location.href===args.url&&(!v||(v.scale===1&&!v.offsetLeft&&!v.offsetTop))
            &&a&&a.href===args.href&&!a.hasAttribute('download')&&(!!(a.relList.contains('sponsored')||a.closest('[data-ad],[data-ad-client],[data-ad-slot],[data-text-ad],[data-ad-format]'))===args.expected_sponsored)&&
            (!a.target||a.target.toLowerCase()==='_self'||args.allow_expected_popup)&&!a.closest('[hidden],[inert],[aria-hidden=true]')&&
            a.getAttribute('aria-disabled')!=='true');
          return receipt;
        })(__ARGS__)""".replace('__VIEWPORT__',VIEWPORT_SCRIPT).replace('__ARGS__',args)
    if mode=='marker_clear':
        return "(()=>{const e=document.getElementById('__brainnet_local_cursor_v1');if(e&&e.dataset.brainnetCursor==='1'){clearTimeout(e.__brainnetFade);clearTimeout(e.__brainnetHide);e.remove();}return {status:'MARKER_CLEARED'};})()"
    if mode=='marker':
        if not valid_point(data):raise ValueError('Coordenadas inválidas.')
        return MARKER_SCRIPT.replace('__ARGS__',json.dumps({'url':url,**{k:data[k] for k in ('x','y','width','height')}},ensure_ascii=True))
    raise ValueError('Operação não permitida.')


def valid_point(data):
    return (all(type(data.get(k)) is int for k in ('x','y','width','height')) and
        32<=data['width']<=8192 and 32<=data['height']<=8192 and
        0<=data['x']<data['width'] and 0<=data['y']<data['height'])


def next_point(width,height,previous,direction,distance=None):
    if type(width) is not int or type(height) is not int or not 32<=width<=8192 or not 32<=height<=8192:
        raise ValueError('Viewport indisponível.')
    x,y=width//2,height//2
    if isinstance(previous,dict) and valid_point(previous) and previous['width']==width and previous['height']==height:
        x,y=previous['x'],previous['y']
    requested=distance
    if requested is not None and (type(requested) is not int or not 1<=requested<=1200):
        raise ValueError('Distância inválida.')
    distance=max(8,min(80,min(width,height)//5)) if requested is None else requested
    if direction=='any':direction='right' if x+distance<width-12 else 'left'
    dx,dy={'direita':(1,0),'right':(1,0),'esquerda':(-1,0),'left':(-1,0),'cima':(0,-1),'baixo':(0,1)}[direction]
    nx=max(12,min(width-12,x+dx*distance));ny=max(12,min(height-12,y+dy*distance))
    if requested is not None and (nx,ny)!=(x+dx*distance,y+dy*distance):
        raise ValueError('Deslocamento solicitado sai da área visível.')
    if (nx,ny)==(x,y):raise ValueError('Limite da direção solicitada.')
    return {'x':nx,'y':ny,'width':width,'height':height,'before':[x,y]}


def cursor_trajectory(point,steps=5):
    """Distinct intermediate CSS viewport points, ending exactly at target."""
    if not valid_point(point):raise ValueError('Coordenadas inválidas.')
    sx,sy=point['before']
    if (sx,sy)==(point['x'],point['y']):raise ValueError('Deslocamento nulo.')
    result=[];last=(sx,sy)
    for i in range(1,steps+1):
        x=round(sx+(point['x']-sx)*i/steps)
        y=round(sy+(point['y']-sy)*i/steps)
        if (x,y)!=last:
            result.append({'x':x,'y':y,'width':point['width'],'height':point['height']})
            last=(x,y)
    return result


def marker_matches(receipt,point):
    return bool(receipt.get('ok') and receipt.get('status')=='MARKER_POSITION_OBSERVED'
        and type(receipt.get('x')) is int and type(receipt.get('y')) is int
        and abs(receipt['x']-point['x'])<=2 and abs(receipt['y']-point['y'])<=2)


def run_local_operation(host,context,mode,*,budget=None,data=None):
    key=context['tab_id']
    expected={'expected_url':context['url'],'expected_generation':context['generation']}
    def check():
        if budget is not None:budget.check_active()
    check()
    # Include native startup in the same bounded observation envelope.
    deadline=min(time.monotonic()+7,budget.deadline_monotonic) if budget is not None else time.monotonic()+7
    start=host.call('local_motor_start',key,{**expected,'authorized':True,'mode':mode,**(data or {})})
    check()
    if time.monotonic()>=deadline:return {'ok':False,'status':'TIMEOUT'}
    if not start.get('ok'):return start
    request_id=start.get('request_id')
    if not isinstance(request_id,str):return {'ok':False,'status':'UNAVAILABLE'}
    while time.monotonic()<deadline:
        check()
        result=host.call('local_motor_poll',key,{**expected,'request_id':request_id})
        # The native call may have outlived this task. Discard late evidence;
        # never infer that an already dispatched native effect was undone.
        check()
        if time.monotonic()>=deadline:return {'ok':False,'status':'TIMEOUT'}
        if not result.get('ok') or result.get('status')!='PENDING':return result
        if budget is not None:budget.cancellation_event.wait(.08)
        else:time.sleep(.08)
    return {'ok':False,'status':'TIMEOUT'}
