"""Bounded browser-local path generation and nonblocking native dispatch."""
import json
import math
import re
import time
import threading
import unicodedata
from browser_local_motor import valid_point, next_point, script_for, marker_matches
from native_browser_authority import native_authority_live

SHAPES=('circulo','quadrado','triangulo','retangulo','oito')

def gesture_intent(text):
    if not isinstance(text,str) or len(text)>240:return None
    s=' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold())
                       if not unicodedata.combining(c)).split()).rstrip('.!')
    if '?' in s:return None
    own=r'(?:o )?(?:(?:seu proprio|seu|proprio) (?:mouse|cursor)|(?:seu )?(?:mouse|cursor) (?:proprio|virtual|interno|da brainnet))'
    scope=r'(?: (?:no navegador(?: interno)?|nesta aba))?'
    pointer=r'(?:'+own+r'|(?:o )?(?:cursor|mouse|ponteiro))'
    match=re.fullmatch(r'(?:faca|desenhe|trace|forme) (?:um )?(circulo|quadrado|triangulo|retangulo|oito) (?:com|usando) '+pointer+scope,s)
    if match:return match[1]
    match=re.fullmatch(r'(?:mova|movimente) '+pointer+r' (?:em (?:forma de |um )?|fazendo (?:um )?)(circulo|quadrado|triangulo|retangulo|oito)'+scope,s)
    if match:return match[1]
    match=re.fullmatch(r'(?:de (?:um )?clique|clique|click)(?: com (?:o )?(?:botao )?| )(direito|esquerdo)(?: (?:com|usando) '+own+r')?'+scope,s)
    if match:return 'click_'+match[1]
    match=re.fullmatch(r'(?:role|rolar|scroll)(?: a pagina)? (?:para )?(cima|baixo)(?: (?:com|usando) '+own+r')?'+scope,s)
    if match:return 'scroll_'+match[1]
    return None

def path_for(width,height,previous,gesture,distance=None):
    if gesture not in SHAPES:
        point=next_point(width,height,previous,gesture,distance=distance)
        sx,sy=point['before'];ex,ey=point['x'],point['y']
        vertices=[(sx,sy),(ex,ey)];frames=max(20,min(100,math.ceil(math.dist(vertices[0],vertices[1])/15)))
    else:
        if type(width) is not int or type(height) is not int or min(width,height)<96 or max(width,height)>8192:
            raise ValueError('Viewport pequeno ou inválido.')
        sx,sy=(previous['x'],previous['y']) if isinstance(previous,dict) and valid_point(previous) and previous['width']==width and previous['height']==height else (width//2,height//2)
        radius=min(110,(min(width,height)-32)//3)
        cx=max(radius+12,min(width-radius-12,sx));cy=max(radius+12,min(height-radius-12,sy))
        if gesture=='circulo':
            outline=[(cx+radius*math.cos(-math.pi/2+2*math.pi*i/48),cy+radius*math.sin(-math.pi/2+2*math.pi*i/48)) for i in range(49)]
        elif gesture=='oito':
            outline=[(cx+radius*math.sin(math.pi*i/32),cy+radius*.55*math.sin(math.pi*i/16)) for i in range(65)]
        elif gesture=='retangulo':
            h=radius//2
            outline=[(cx-radius,cy-h),(cx+radius,cy-h),(cx+radius,cy+h),(cx-radius,cy+h),(cx-radius,cy-h)]
        elif gesture=='quadrado':
            outline=[(cx-radius,cy-radius),(cx+radius,cy-radius),(cx+radius,cy+radius),(cx-radius,cy+radius),(cx-radius,cy-radius)]
        else:
            outline=[(cx+radius*math.cos(-math.pi/2+2*math.pi*i/3),cy+radius*math.sin(-math.pi/2+2*math.pi*i/3)) for i in range(4)]
        vertices=[(sx,sy),*outline];frames=64
    total=sum(math.dist(v,w) for v,w in zip(vertices,vertices[1:]))
    result=[[round(sx),round(sy)]]
    for v,w in zip(vertices,vertices[1:]):
        n=max(1,round(frames*math.dist(v,w)/max(1,total)))
        for i in range(1,n+1):
            u=i/n
            if gesture not in SHAPES:u=u*u*(3-2*u)
            xy=[round(v[0]+(w[0]-v[0])*u),round(v[1]+(w[1]-v[1])*u)]
            if xy!=result[-1]:result.append(xy)
    if not 2<=len(result)<=120:raise ValueError('Trajetória inválida.')
    return result

def path_to_point(point,previous=None):
    """Generic movement from observed cursor position to an observed CSS point."""
    if not valid_point(point):raise ValueError('Ponto inválido.')
    width,height=point['width'],point['height']
    start=[previous['x'],previous['y']] if (isinstance(previous,dict) and valid_point(previous)
        and previous['width']==width and previous['height']==height) else [width//2,height//2]
    end=[point['x'],point['y']]
    if start==end:start=[end[0]-1 if end[0]>0 else end[0]+1,end[1]]
    count=max(1,math.ceil(math.dist(start,end)/24))
    if count>=120:raise ValueError('Trajetória extensa demais.')
    points=[start]
    for i in range(1,count+1):
        xy=[round(start[k]+(end[k]-start[k])*i/count) for k in range(2)]
        if xy!=points[-1]:points.append(xy)
    if not validate_path(points,width,height):raise ValueError('Trajetória não fundamentada.')
    return points

def validate_path(points,width,height):
    return (isinstance(points,list) and 2<=len(points)<=120 and
        all(isinstance(p,list) and len(p)==2 and valid_point({'x':p[0],'y':p[1],'width':width,'height':height}) for p in points)
        and all(math.dist(a,b)<=40 for a,b in zip(points,points[1:])))

def event_plan(gesture,x,y):
    base={'x':x,'y':y}
    if gesture in ('click_direito','click_esquerdo'):
        button='right' if gesture.endswith('direito') else 'left'
        return [{**base,'type':'mousePressed','button':button,'buttons':2 if button=='right' else 1,'clickCount':1},
                {**base,'type':'mouseReleased','button':button,'buttons':0,'clickCount':1}]
    if gesture in ('scroll_cima','scroll_baixo'):
        return [{**base,'type':'mouseWheel','deltaX':0,'deltaY':-480 if gesture.endswith('cima') else 480}]
    raise ValueError('Evento não permitido.')

class PointerJob:
    """One GUI-thread timer, limited path/event queue, no blocking GUI waits."""
    def __init__(self,host,key,row,core,url,generation,args,*,command_authority=None):
        if not native_authority_live(command_authority):
            raise PermissionError('Autoridade de efeito nativo ausente ou revogada.')
        self.command_authority=command_authority
        from System.Windows.Forms import Timer
        self.host,self.key,self.row,self.core=host,key,row,core
        self.url,self.generation=url,generation
        self.cancel=args.get('cancel_event')
        if not isinstance(self.cancel,threading.Event) or self.cancel.is_set():
            raise ValueError('Autorização de gesto indisponível.')
        self.width,self.height=args.get('width'),args.get('height')
        self.size=(int(row['control'].Width),int(row['control'].Height))
        self.mode=args.get('mode')
        self.points=args.get('points')
        self.events=[]
        self.expected_link=args.get('expected_link')
        self.allow_expected_popup=args.get('allow_expected_popup') is True
        self.expected_sponsored=args.get('expected_sponsored') is True
        if self.expected_sponsored and self.expected_link is None:raise ValueError('Publicidade sem alvo confirmado.')
        if self.allow_expected_popup and self.expected_link is None:raise ValueError('Popup sem alvo observado.')
        self.expected_field=args.get('expected_field')
        if self.expected_field is not None and (not isinstance(self.expected_field,dict)
                or self.expected_link is not None or self.mode!='pointer_event' or args.get('gesture')!='click_esquerdo'):
            raise ValueError('Campo de clique inválido.')
        if self.expected_link is not None:
            from internal_browser import observed_link_policy
            _,reason=observed_link_policy(self.expected_link)
            if self.mode!='pointer_event' or args.get('gesture')!='click_esquerdo' or reason:
                raise ValueError('Alvo de clique inválido.')
        if self.mode=='pointer_path':
            if not validate_path(self.points,self.width,self.height):raise ValueError('Trajetória não fundamentada.')
        elif self.mode=='pointer_event':
            if not valid_point(args):raise ValueError('Ponto inválido.')
            self.points=[[args['x'],args['y']]]
            self.events=event_plan(args.get('gesture'),args['x'],args['y'])
        else:raise ValueError('Modo inválido.')
        self.index=0;self.tasks=[];self.observed=[];self.dispatched=0
        self.event_checked=False
        self.result=None;self.started=time.monotonic()
        self.timer=Timer();self.timer.Interval=16
        self.timer.Tick+=self.tick
        self.timer.Start()

    def finish(self,status):
        if self.result is not None:return
        self.timer.Stop();self.timer.Dispose()
        self.result={'ok':status in ('PATH_OBSERVED','EVENT_DISPATCHED'),'status':status,
                     'trajectory':self.observed,'events_dispatched':self.dispatched}

    def current(self):
        return (native_authority_live(self.command_authority) and not self.cancel.is_set() and time.monotonic()-self.started<7
            and self.host.active==self.key and self.host.tabs.get(self.key) is self.row
            and self.row.get('status')=='LOADED' and self.row['generation']==self.generation
            and self.row['control'].Visible and str(self.core.Source)==self.url
            and self.size==(int(self.row['control'].Width),int(self.row['control'].Height)))

    def tick(self,*_):
        try:
            if not self.current():self.finish('TARGET_CHANGED_OR_CANCELLED');return
            if self.tasks:
                if not all(t.IsCompleted for t in self.tasks):return
                if any(t.IsFaulted or t.IsCanceled for t in self.tasks):self.finish('UNAVAILABLE');return
                if self.mode=='pointer_path':
                    x,y=self.points[self.index-1]
                    receipt=json.loads(str(self.tasks[-1].Result))
                    if not marker_matches({'ok':True,**receipt},{'x':x,'y':y}):
                        self.finish('MARKER_UNCONFIRMED');return
                    self.observed.append([receipt['x'],receipt['y']])
                    self.row['virtual_cursor']={'x':receipt['x'],'y':receipt['y'],'width':self.width,'height':self.height}
                elif self.mode=='pointer_event' and not self.event_checked:
                    receipt=json.loads(str(self.tasks[-1].Result))
                    marker=receipt.get('previous') or {}
                    x,y=self.points[0]
                    previous=self.row.get('virtual_cursor') or {}
                    if (receipt.get('url')!=self.url or receipt.get('width')!=self.width or receipt.get('height')!=self.height
                        or not valid_point(marker) or not valid_point(previous)
                        or [marker['x'],marker['y']]!=[x,y] or [previous['x'],previous['y']]!=[x,y]
                        or (self.expected_link is not None and receipt.get('link_match') is not True)
                        or (self.expected_field is not None and receipt.get('field_match') is not True)):
                        self.finish('MARKER_UNCONFIRMED');return
                    self.event_checked=True
                self.tasks=[]
            if self.mode=='pointer_event':
                if self.dispatched:self.finish('EVENT_DISPATCHED');return
                if not self.event_checked:
                    mode='field_hit' if self.expected_field is not None else 'link_hit' if self.expected_link is not None else 'viewport'
                    self.tasks=[self.core.ExecuteScriptAsync(script_for(mode,self.url,
                        {'x':self.points[0][0],'y':self.points[0][1],'href':self.expected_link,'field':self.expected_field,'allow_expected_popup':self.allow_expected_popup,'expected_sponsored':self.expected_sponsored}))]
                    return
                # Refresh the visual marker when acting at a remembered position.
                # The independent hit-test above remains the authority for the event.
                x,y=self.points[0]
                if not self.current():self.finish('TARGET_CHANGED_OR_CANCELLED');return
                self.core.ExecuteScriptAsync(script_for('marker',self.url,{'x':x,'y':y,'width':self.width,'height':self.height}))
                if not self.current():self.finish('TARGET_CHANGED_OR_CANCELLED');return
                # Authorize only the exact, currently hit link, for this click.
                if self.allow_expected_popup:
                    self.row['expected_popup']={'href':self.expected_link,'generation':self.generation,
                        'source':self.url,'deadline':time.monotonic()+2,'cancel':self.cancel,
                        'command_authority':self.command_authority}
                # Both button transitions are queued together, never held across turns.
                for event in self.events:
                    self.tasks.append(self.core.CallDevToolsProtocolMethodAsync('Input.dispatchMouseEvent',json.dumps(event)))
                    self.dispatched+=1
                from execution_authority import BrowserResultGrant
                if type(self.command_authority) is BrowserResultGrant:
                    self.command_authority.note_native_click_dispatch(self.key,self.url,self.generation,self.expected_link,self.dispatched)
                return
            if self.index>=len(self.points):self.finish('PATH_OBSERVED');return
            x,y=self.points[self.index];self.index+=1
            if not self.current():self.finish('TARGET_CHANGED_OR_CANCELLED');return
            if self.index>1:
                self.tasks.append(self.core.CallDevToolsProtocolMethodAsync('Input.dispatchMouseEvent',
                    json.dumps({'type':'mouseMoved','x':x,'y':y,'button':'none','buttons':0})))
                self.dispatched+=1
            if not self.current():self.finish('TARGET_CHANGED_OR_CANCELLED');return
            self.tasks.append(self.core.ExecuteScriptAsync(script_for('marker',self.url,
                {'x':x,'y':y,'width':self.width,'height':self.height})))
        except Exception:self.finish('UNAVAILABLE')


def navigation_dispatch_receipt(pointer,clock=time.monotonic):
    """Retain evidence of two queued click transitions across navigation.

    No success assumed, no second click authorized. The destination still
    must be observed separately by the caller.
    """
    if not isinstance(pointer,dict) or not isinstance(pointer.get('id'),str):return None
    job=pointer.get('job')
    if (job is None or getattr(job,'mode',None)!='pointer_event' or not getattr(job,'expected_link',None)
            or getattr(job,'dispatched',None)!=2):return None
    return {'id':pointer['id'],'url':job.url,'generation':job.generation,'expires':clock()+10,
            'result':{'ok':False,'status':'NAVIGATION_AFTER_DISPATCH','events_dispatched':2,'trajectory':[]}}


def read_navigation_dispatch_receipt(receipt,args,clock=time.monotonic):
    if (not isinstance(receipt,dict) or not isinstance(args,dict) or clock()>=receipt.get('expires',0)
            or receipt.get('id')!=args.get('request_id') or receipt.get('url')!=args.get('expected_url')
            or receipt.get('generation')!=args.get('expected_generation')):return None
    return dict(receipt['result'])
