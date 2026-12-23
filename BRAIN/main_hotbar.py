"""Native floating palette for the existing MasterShell (no second Kernel).

The narrow child webview API transports explicit user text to the existing
MasterShell chat, so the normal archive, routing and authority checks remain
the source of truth. Only the local shell URL is admitted.
"""
from threading import RLock, Timer
from urllib.parse import urlsplit, parse_qs
import json
import uuid
from time import monotonic

RAIL_WIDTH, RAIL_HEIGHT = 72, 284
CHAT_WIDTH, CHAT_HEIGHT = 440, 520


def _work_area(screen):
    frame = getattr(screen, 'frame', None)
    try:
        return int(frame.X), int(frame.Y), int(frame.Width), int(frame.Height)
    except (AttributeError, TypeError, ValueError):
        return int(screen.x), int(screen.y), int(screen.width), int(screen.height)


def choose_work_area(screens, x, y):
    areas = [_work_area(screen) for screen in screens]
    areas = [area for area in areas if area[2] >= RAIL_WIDTH and area[3] >= RAIL_HEIGHT]
    if not areas:
        raise ValueError('Monitor sem espaço para a hotbar.')
    return next((a for a in areas if a[0] <= x < a[0]+a[2] and a[1] <= y < a[1]+a[3]), areas[0])


def hotbar_geometry(area, chat=False):
    x, y, w, h = area
    width = min(w, CHAT_WIDTH if chat else RAIL_WIDTH)
    height = min(h, CHAT_HEIGHT if chat else RAIL_HEIGHT)
    return x+w-width, y+(h-height)//2, width, height


def local_hotbar_url(origin):
    parsed = urlsplit(origin)
    if parsed.scheme != 'http' or parsed.hostname not in ('localhost','127.0.0.1') or not parsed.port or parsed.username or parsed.password:
        raise ValueError('Origem da GUI local inválida.')
    return f'{parsed.scheme}://{parsed.netloc}/?hotbar=1'


class HotbarAPI:
    """Exposes only this window's presentation operations to JavaScript."""
    def __init__(self, session):
        self._session = session

    def ready(self):
        return self._session.ready()

    def set_chat(self, expanded):
        return self._session.resize_chat(expanded)

    def send(self, text):
        return self._session.submit(text)

    def status(self):
        return self._session.status()

    def microphone(self):
        return self._session.microphone()

    def restore(self):
        if not self._session.trusted():
            return {'ok':False,'error':'Origem indisponível.'}
        self._session.close()
        return {'ok':True}


class HotbarSession:
    def __init__(self, main, origin, create_window, area, on_closed, voice_status=None, voice_toggle=None):
        self.main=main
        self.url=local_hotbar_url(origin)
        self.create_window=create_window
        self.area=area
        self.on_closed=on_closed
        self.voice_status=voice_status
        self.voice_toggle=voice_toggle
        self.window=None
        self._lock=RLock()
        self._timer=None
        self._ready=False
        self._closed=False
        self._restore_on_close=True
        self._pending=None
        self._last=None

    def start(self):
        x,y,w,h=hotbar_geometry(self.area)
        window=self.create_window('BRAINNET · Hotbar',url=self.url,js_api=HotbarAPI(self),
                                  width=w,height=h,x=x,y=y,min_size=(RAIL_WIDTH,RAIL_HEIGHT),
                                  transparent=True,frameless=True,on_top=True,focus=True,
                                  resizable=False,easy_drag=False,shadow=False,text_select=True,
                                  background_color='#0d1119')
        if window is None:
            raise RuntimeError('Janela flutuante indisponível.')
        with self._lock:
            self.window=window
            window.events.closed += self._native_closed
            self._timer=Timer(15,self._startup_timeout)
            self._timer.daemon=True
            self._timer.start()

    def trusted(self):
        with self._lock:
            window=self.window
            if self._closed or window is None:return False
        try:
            actual=urlsplit(window.get_current_url() or '')
            expected=urlsplit(self.url)
            return (actual.scheme,actual.netloc,actual.path)==(expected.scheme,expected.netloc,expected.path) and parse_qs(actual.query).get('hotbar')==['1']
        except Exception:
            return False

    def _voice_active(self):
        try:
            state=self.voice_status() if self.voice_status else None
            return state.get('active') is True if isinstance(state,dict) and state.get('ok') else False
        except Exception:return False

    def ready(self):
        if not self.trusted():return {'ok':False,'error':'Hotbar ainda não carregada.'}
        with self._lock:
            if self._closed:return {'ok':False,'error':'Hotbar encerrada.'}
            if self._ready:return {'ok':True,'voice_active':self._voice_active()}
            self._ready=True
            window=self.window
            if self._timer:self._timer.cancel()
        # Never hide the main window before the actual floating UI is ready.
        try:
            self.main.hide()
            with self._lock:closed,restore=self._closed,self._restore_on_close
            if closed:
                if restore:self.main.show()
                return {'ok':False,'error':'Hotbar encerrada.'}
            window.show()
        except Exception:
            self.close()
            return {'ok':False,'error':'Não foi possível ativar a janela flutuante.'}
        return {'ok':True,'voice_active':self._voice_active()}

    def _startup_timeout(self):
        with self._lock:
            if self._ready or self._closed:return
        self.close()

    def _native_closed(self):
        self.close(destroy=False)

    def close(self, restore=True, destroy=True):
        with self._lock:
            if self._closed:return
            self._closed=True
            self._restore_on_close=restore
            window=self.window
            self.window=None
            if self._timer:self._timer.cancel()
        if restore:
            try:self.main.show()
            except Exception:pass
        if destroy and window is not None:
            try:window.destroy()
            except Exception:pass
        self.on_closed(self,restore)

    def resize_chat(self, expanded):
        if type(expanded) is not bool or not self.trusted():
            return {'ok':False,'error':'Janela indisponível ou tamanho inválido.'}
        x,y,w,h=hotbar_geometry(self.area,expanded)
        try:
            window=self.window
            if window is None:raise RuntimeError('window closed')
            window.resize(w,h)
            window.move(x,y)
            return {'ok':True,'expanded':expanded}
        except Exception:
            return {'ok':False,'error':'Não foi possível alterar o tamanho.'}

    def submit(self,text):
        if not isinstance(text,str) or not 1<=len(text.strip())<=4000:
            return {'ok':False,'error':'Digite uma mensagem de até 4.000 caracteres.'}
        if not self.trusted():return {'ok':False,'error':'Janela indisponível.'}
        with self._lock:
            if not self._ready or self._closed:return {'ok':False,'error':'Hotbar não está pronta.'}
            if self._pending:return {'ok':False,'error':'Aguarde a resposta anterior.'}
            rid=uuid.uuid4().hex
            self._pending={'id':rid,'text':text.strip(),'claimed':False,'created':monotonic()}
            self._last=None
        try:
            # Only the ID crosses the DOM event; main must claim it once.
            self.main.evaluate_js("window.dispatchEvent(new CustomEvent('aios:hotbar_request',{detail:"+json.dumps(rid)+"}));")
        except Exception:
            with self._lock:
                if self._pending and self._pending['id']==rid:self._pending=None
            return {'ok':False,'error':'Conversa principal indisponível.'}
        return {'ok':True,'id':rid}

    def claim(self,rid):
        with self._lock:
            if self._closed or not self._pending or self._pending['id']!=rid or self._pending['claimed']:
                return {'ok':False,'error':'Solicitação não disponível.'}
            self._pending['claimed']=True
            return {'ok':True,'text':self._pending['text']}

    def complete(self,rid,reply,status):
        if not isinstance(reply,str) or not isinstance(status,str):
            return {'ok':False,'error':'Resposta inválida.'}
        with self._lock:
            if not self._pending or self._pending['id']!=rid or not self._pending['claimed']:
                return {'ok':False,'error':'Solicitação não disponível.'}
            self._last={'id':rid,'reply':reply[:500000],'status':status[:80]}
            self._pending=None
        return {'ok':True}

    def status(self):
        if not self.trusted():return {'ok':False,'error':'Janela indisponível.'}
        with self._lock:
            # A broken main JS listener must not lock the child forever.
            # Once claimed, however, the ordinary Kernel cancellation and
            # timeout rules remain authoritative; never redispatch a turn.
            if self._pending and not self._pending['claimed'] and monotonic()-self._pending['created']>15:
                self._last={'id':self._pending['id'],'reply':'Conversa principal não recebeu a solicitação.','status':'UNAVAILABLE'}
                self._pending=None
            return {'ok':True,'pending':self._pending is not None,'result':dict(self._last) if self._last else None}

    def microphone(self):
        if not self.trusted() or not self.voice_status or not self.voice_toggle:
            return {'ok':False,'error':'Microfone indisponível.'}
        try:
            state=self.voice_status()
            if not isinstance(state,dict) or state.get('ok') is not True:
                return {'ok':False,'error':'Microfone indisponível.'}
            return self.voice_toggle(not bool(state.get('active')))
        except Exception:
            return {'ok':False,'error':'Falha ao alternar microfone.'}
