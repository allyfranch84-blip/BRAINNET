"""Native floating palette for the existing MasterShell (no second Kernel).

The narrow child webview API transports explicit user text to the existing
MasterShell chat, so the normal archive, routing and authority checks remain
the source of truth. Only the local shell URL is admitted.
"""
from threading import RLock, Timer
from urllib.parse import urlsplit, parse_qs
import json
import uuid
import os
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


EDGES = ('left','right','top','bottom')


def clamp(value, low, high):
    return max(low,min(high,value))


def dock_position(area, size, edge='right', anchor=None):
    """Place the entire *observed* native window inside one work area."""
    x,y,w,h=area
    width,height=size
    if width>w or height>h:
        raise ValueError('Janela maior que a área útil do monitor.')
    if edge in ('left','right'):
        along=y+h/2 if anchor is None else anchor
        return (x if edge=='left' else x+w-width,
                int(clamp(round(along-height/2),y,y+h-height)),width,height)
    if edge in ('top','bottom'):
        along=x+w/2 if anchor is None else anchor
        return (int(clamp(round(along-width/2),x,x+w-width)),
                y if edge=='top' else y+h-height,width,height)
    raise ValueError('Borda inválida.')


def nearest_edge(area, point, previous=None, hysteresis=22):
    x,y,w,h=area
    px,py=point
    distances={'left':abs(px-x),'right':abs(px-(x+w-1)),
               'top':abs(py-y),'bottom':abs(py-(y+h-1))}
    edge=min(distances,key=distances.get)
    if previous in distances and distances[previous]<=distances[edge]+hysteresis:
        return previous
    return edge


def hotbar_geometry(area, chat=False, edge='right', anchor=None, scale=1.0):
    _,_,w,h=area
    if chat:
        logical=(CHAT_WIDTH,CHAT_HEIGHT)
    else:
        logical=(RAIL_WIDTH,RAIL_HEIGHT) if edge in ('left','right') else (RAIL_HEIGHT,RAIL_WIDTH)
    size=(min(w,round(logical[0]*scale)), min(h,round(logical[1]*scale)))
    return dock_position(area,size,edge,anchor)


def _region_parts(width,height,edge,chat,scale):
    """Canonical right-attached contour, reflected/rotated for each edge.
    The native mask covers the CSS rail and optional rounded chat, not the
    invisible bounding rectangle. Flared shoulders follow the CSS arcs.
    """
    W,H=(width,height) if edge in ('left','right') else (height,width)
    t=min(W,round(64*scale));length=min(H,round(228*scale))
    radius=min(t//2,round(29*scale));f=max(1,round(19*scale));curve=max(1,round(18*scale))
    L=W-t;T=(H-length)//2;B=T+length
    def transform(rect):
        l,t,r,b=rect
        if edge=='left':return (W-r,t,W-l,b)
        if edge=='bottom':return (t,l,b,r)
        if edge=='top':return (t,W-r,b,W-l)
        return rect
    def clip(rect):
        l,t,r,b=rect
        return (max(0,l),max(0,t),min(W,r),min(H,b))
    parts=[('round',transform((L,T,W,B)),radius),
           ('rect',transform((W-radius,T,W,B)),0)]
    # CSS radial-gradient shoulders: subtract the quarter circle from the
    # small edge rectangle. Do not mask the entire rectangular window.
    for center_y,rect in ((T-curve,(W-f,T-curve,W,T+1)),(B+curve,(W-f,B-1,W,B+curve))):
        r=clip(rect)
        if r[2]>r[0] and r[3]>r[1]:
            cx=W-f
            e=(cx-curve,center_y-curve,cx+curve,center_y+curve)
            parts.append(('flare',transform(r),transform(e)))
    if chat:
        pad=round(8*scale);r=(pad,pad,L-pad,H-pad)
        if r[2]>r[0] and r[3]>r[1]:
            parts.append(('round',transform(r),round(23*scale)))
    return parts


class Win32Dock:
    """Move and shape only our own hotbar HWND in native monitor coordinates.
    No cursor injection, global listeners or background input collection.
    """
    def __init__(self,window):
        import ctypes
        from ctypes import wintypes
        import win32api,win32gui,win32con,win32process
        self.api,self.gui,self.con,self.process=win32api,win32gui,win32con,win32process
        self.window=window
        self.ctypes=ctypes
        self.user,self.gdi=ctypes.windll.user32,ctypes.windll.gdi32
        self.user.SetWindowRgn.argtypes=[wintypes.HWND,wintypes.HANDLE,wintypes.BOOL]
        self.user.SetWindowRgn.restype=ctypes.c_int
        if hasattr(self.user,'GetDpiForWindow'):
            self.user.GetDpiForWindow.argtypes=[wintypes.HWND]
            self.user.GetDpiForWindow.restype=wintypes.UINT
        for name,n in [('CreateRectRgn',4),('CreateRoundRectRgn',6),('CreateEllipticRgn',4)]:
            fn=getattr(self.gdi,name)
            fn.argtypes=[ctypes.c_int]*n
            fn.restype=wintypes.HANDLE
        self.gdi.CombineRgn.argtypes=[wintypes.HANDLE]*3+[ctypes.c_int]
        self.gdi.CombineRgn.restype=ctypes.c_int
        self.gdi.DeleteObject.argtypes=[wintypes.HANDLE]
        self.gdi.DeleteObject.restype=wintypes.BOOL
        self._last_rect=None
        self._mode_key=None
        self._native_size=None
        self._shape_key=None
        self._style_chat=None
        self.clipped=False

    def _hwnd(self,window=None):
        hwnd=int((self.window if window is None else window).native.Handle.ToInt64())
        if not self.gui.IsWindow(hwnd) or self.process.GetWindowThreadProcessId(hwnd)[1]!=os.getpid():
            raise RuntimeError('Janela nativa inválida.')
        return hwnd

    def point(self):
        return tuple(self.api.GetCursorPos())

    def monitor(self,point):
        handle=self.api.MonitorFromPoint(tuple(map(int,point)),2)
        l,t,r,b=self.api.GetMonitorInfo(handle)['Work']
        scale=1.0
        try:
            c=self.ctypes;x,y=c.c_uint(),c.c_uint()
            getdpi=c.windll.shcore.GetDpiForMonitor
            getdpi.argtypes=[c.c_void_p,c.c_int,c.POINTER(c.c_uint),c.POINTER(c.c_uint)]
            getdpi.restype=c.c_long
            if getdpi(c.c_void_p(int(handle)),0,c.byref(x),c.byref(y))==0 and 72<=x.value<=480:
                scale=x.value/96
        except Exception:pass
        return (l,t,r-l,b-t),scale

    def main_monitor(self,window):
        l,t,r,b=self.gui.GetWindowRect(self._hwnd(window))
        return self.monitor(((l+r)//2,(t+b)//2))

    def contains_cursor(self):
        l,t,r,b=self.gui.GetWindowRect(self._hwnd())
        x,y=self.point()
        return l<=x<r and t<=y<b

    def _shape(self,hwnd,w,h,edge,chat,scale):
        key=(w,h,edge,chat,scale)
        if key==self._shape_key:return
        g=self.gdi
        total=g.CreateRectRgn(0,0,0,0)
        if not total:raise RuntimeError('Recorte da hotbar indisponível.')
        try:
            for kind,rect,extra in _region_parts(w,h,edge,chat,scale):
                if kind=='round':
                    piece=g.CreateRoundRectRgn(*rect,max(1,extra*2),max(1,extra*2))
                else:piece=g.CreateRectRgn(*rect)
                if not piece:raise RuntimeError('Recorte inválido.')
                try:
                    if kind=='flare':
                        hole=g.CreateEllipticRgn(*extra)
                        if not hole:raise RuntimeError('Contorno inválido.')
                        try:
                            if not g.CombineRgn(piece,piece,hole,4):raise RuntimeError('Curva indisponível.')
                        finally:g.DeleteObject(hole)
                    if not g.CombineRgn(total,total,piece,2):raise RuntimeError('Contorno indisponível.')
                finally:g.DeleteObject(piece)
            # The OS owns the combined HRGN after success.
            if not self.user.SetWindowRgn(hwnd,total,True):raise RuntimeError('Não foi possível recortar a janela.')
            total=None
            self._shape_key=key
        finally:
            if total:g.DeleteObject(total)

    def _style(self,chat):
        # Edge WebView2 transparency can expose the default white WinForms
        # backing surface. Use a dark backing and a native glass alpha only
        # for the expanded chat; the shaped collapsed rail stays opaque.
        if self._style_chat==chat:return
        try:
            from System import Action
            from System.Drawing import Color
            form=self.window.native
            def apply():
                form.BackColor=Color.FromArgb(13,17,25)
                form.Opacity=0.92 if chat else 1.0
            if form.InvokeRequired:form.Invoke(Action(apply))
            else:apply()
            self._style_chat=chat
        except Exception:
            # Region and placement still work without the optional glass alpha.
            pass

    def place(self,area,edge,anchor,chat,scale):
        hwnd=self._hwnd()
        flags=self.con.SWP_NOACTIVATE|self.con.SWP_NOOWNERZORDER
        target=hotbar_geometry(area,chat,edge,anchor,scale)
        mode=(edge in ('left','right'),chat,scale)
        prior=getattr(self,'_mode_key',None)
        # Remember OS-enforced dimensions for this orientation and DPI while
        # dragging, avoiding an oversized intermediate rect at every step.
        if prior==mode and getattr(self,'_native_size',None):
            target=dock_position(area,self._native_size,edge,anchor)
        elif prior is None and not chat:
            l0,t0,r0,b0=self.gui.GetWindowRect(hwnd)
            w0,h0=r0-l0,b0-t0
            if abs(h0-target[3])<=2 and target[2]<=w0<=target[2]+round(80*scale):
                target=dock_position(area,(w0,h0),edge,anchor)
        if target!=self._last_rect:
            self.gui.SetWindowPos(hwnd,self.con.HWND_TOPMOST,*target,flags)
        l,t,r,b=self.gui.GetWindowRect(hwnd)
        # Windows can enlarge a min-track size (e.g. 72 px to 120 px).
        # Clamp the measured dimensions, never just the requested size.
        corrected=dock_position(area,(r-l,b-t),edge,anchor)
        if (l,t,r-l,b-t)!=corrected:
            self.gui.SetWindowPos(hwnd,self.con.HWND_TOPMOST,*corrected,flags|self.con.SWP_NOSIZE)
            l,t,r,b=self.gui.GetWindowRect(hwnd)
        ax,ay,aw,ah=area
        if not (ax<=l<r<=ax+aw and ay<=t<b<=ay+ah):
            raise RuntimeError('Windows não confirmou o encaixe no monitor.')
        self._last_rect=corrected
        self._mode_key=mode
        self._native_size=(r-l,b-t)
        actual_scale=scale
        try:
            dpi=self.user.GetDpiForWindow(hwnd)
            if 72<=dpi<=480:actual_scale=dpi/96
        except (AttributeError,TypeError,OSError):pass
        self._style(chat)
        try:
            self._shape(hwnd,r-l,b-t,edge,chat,actual_scale)
            self.clipped=True
        except Exception:
            # A backend without HRGN support still keeps correct geometry.
            # The dark backing prevents the old white gutter when supported.
            self.clipped=False
        return l,t,r-l,b-t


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

    def dock(self, gesture):
        return self._session.dock(gesture)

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
        self.edge='right'
        self.anchor=None
        self.scale=1.0
        self.expanded=False
        self._native=None
        self._drag_until=0.0

    def start(self):
        x,y,w,h=hotbar_geometry(self.area)
        window=self.create_window('BRAINNET · Hotbar',url=self.url,js_api=HotbarAPI(self),
                                  width=w,height=h,x=x,y=y,min_size=(RAIL_WIDTH,RAIL_WIDTH),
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
            if self._ready:return {'ok':True,'voice_active':self._voice_active(),'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
            self._ready=True
            window=self.window
            if self._timer:self._timer.cancel()
        # Never hide the main window before the actual floating UI is ready.
        try:
            if os.name=='nt':
                self._native=Win32Dock(window)
                self.area,self.scale=self._native.main_monitor(self.main)
                self._native.place(self.area,self.edge,self.anchor,False,self.scale)
            self.main.hide()
            with self._lock:closed,restore=self._closed,self._restore_on_close
            if closed:
                if restore:self.main.show()
                return {'ok':False,'error':'Hotbar encerrada.'}
            window.show()
        except Exception:
            self.close()
            return {'ok':False,'error':'Não foi possível ativar a janela flutuante.'}
        return {'ok':True,'voice_active':self._voice_active(),'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}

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

    def _place(self,expanded):
        if self.window is None:raise RuntimeError('window closed')
        if self._native is not None:
            return self._native.place(self.area,self.edge,self.anchor,expanded,self.scale)
        x,y,w,h=hotbar_geometry(self.area,expanded,self.edge,self.anchor,self.scale)
        self.window.resize(w,h)
        self.window.move(x,y)
        return x,y,w,h

    def resize_chat(self, expanded):
        if type(expanded) is not bool or not self.trusted():
            return {'ok':False,'error':'Janela indisponível ou tamanho inválido.'}
        try:
            with self._lock:
                self._place(expanded)
                self.expanded=expanded
            return {'ok':True,'expanded':expanded,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
        except Exception:
            return {'ok':False,'error':'Não foi possível alterar o tamanho.'}

    def dock(self,gesture):
        """An explicit grip gesture only; no idle polling or stored cursor data."""
        if gesture not in ('start','move','end','cancel','refresh',*EDGES) or not self.trusted():
            return {'ok':False,'error':'Encaixe indisponível.'}
        try:
            with self._lock:
                if self._closed or not self._ready or self._native is None:
                    return {'ok':False,'error':'Encaixe nativo indisponível.'}
                if gesture=='cancel':
                    self._drag_until=0.
                    return {'ok':True,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
                if gesture=='refresh':
                    if self._drag_until>monotonic():return {'ok':True,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
                    self._place(self.expanded)
                    return {'ok':True,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
                if gesture in EDGES:
                    self._drag_until=0.
                    self.edge=gesture;self.anchor=None
                    self._place(self.expanded)
                    return {'ok':True,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
                if gesture=='start':
                    if not self._native.contains_cursor():
                        return {'ok':False,'error':'Use a alça da hotbar.'}
                    self._drag_until=monotonic()+30
                    return {'ok':True,'edge':self.edge,'clipped':getattr(self._native,'clipped',None)}
                if monotonic()>self._drag_until:
                    self._drag_until=0.
                    return {'ok':False,'error':'Arraste encerrado.'}
                if gesture=='end':self._drag_until=0.
                point=self._native.point()
                area,scale=self._native.monitor(point)
                same_monitor=area==self.area
                edge=nearest_edge(area,point,self.edge if same_monitor else None,22*scale)
                desired=point[1] if edge in ('left','right') else point[0]
                # Viscous tracking along a single edge. Crossing screens or
                # rotating always clamps immediately to the new monitor.
                if gesture=='move' and same_monitor and edge==self.edge and self.anchor is not None:
                    desired=self.anchor+.42*(desired-self.anchor)
                self.area,self.scale,self.edge,self.anchor=area,scale,edge,desired
                self._place(self.expanded)
                return {'ok':True,'edge':edge,'clipped':getattr(self._native,'clipped',None)}
        except Exception:
            self._drag_until=0.
            return {'ok':False,'error':'Windows não confirmou o encaixe.'}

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
