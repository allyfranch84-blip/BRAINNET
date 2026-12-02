"""A single independent, nonactivating, click-through Windows screen marker.

All window creation, movement and destruction run on the trusted GUI thread.
This is a visual motor effector; it does not inject input into other apps.
"""
import ctypes as C
from ctypes import wintypes as W
import threading
import time
from own_cursor import desktop_path,contains
from browser_chat_overlay import NativeChatOverlay

SIZE=26

class DesktopMarker(NativeChatOverlay):
    def __init__(self):
        super().__init__()
        self.u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
        self.u.SetWindowPos.restype=W.BOOL
        self.u.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
        self.u.GetWindowRect.restype=W.BOOL
        self.u.IsWindowVisible.argtypes=[W.HWND]
        self.u.IsWindowVisible.restype=W.BOOL

    def move(self,point):
        x,y=point;left,top=x-SIZE//2,y-SIZE//2
        if not self.hwnd or not self.u.IsWindow(self.hwnd):
            from PIL import Image, ImageDraw
            # Layered, transparent to input, tool window, no activation.
            self.hwnd=self.u.CreateWindowExW(0x80000|0x20|0x08000000|0x80,
                'STATIC','BRAINNET pointer',0x80000000,left,top,SIZE,SIZE,None,None,None,None)
            if not self.hwnd:raise OSError(C.get_last_error(),'CreateWindowExW')
            image=Image.new('RGBA',(SIZE,SIZE),(0,0,0,0));draw=ImageDraw.Draw(image)
            draw.ellipse((2,2,23,23),fill=(0,0,0,120),outline=(0,234,255,255),width=2)
            draw.line((5,13,21,13),fill=(0,234,255,255),width=1)
            draw.line((13,5,13,21),fill=(0,234,255,255),width=1)
            try:self.present_image(image,left,top)
            except Exception:
                self.close();raise
        # HWND_TOPMOST; SWP_NOACTIVATE | SWP_SHOWWINDOW. Never moves the OS cursor.
        if not self.u.SetWindowPos(self.hwnd,W.HWND(-1),left,top,SIZE,SIZE,0x10|0x40):
            raise OSError(C.get_last_error(),'SetWindowPos')
        rect=W.RECT()
        if not self.u.GetWindowRect(self.hwnd,C.byref(rect)) or not self.u.IsWindowVisible(self.hwnd):
            raise RuntimeError('Marker position unavailable')
        return (rect.left+SIZE//2,rect.top+SIZE//2)


class DesktopOwnCursor:
    def __init__(self,window):
        self.window=window;self.marker=None;self.job=None;self.position=None;self.hooked=False
        self.lock=threading.Lock()
        self.on_observed=None

    def _invoke(self,callback):
        form=getattr(self.window,'native',None)
        if form is None or form.IsDisposed:raise RuntimeError('Trusted Windows host unavailable')
        from System import Action
        result={}
        def work():
            try:result['value']=callback(form)
            except Exception as exc:result['error']=exc
        if form.InvokeRequired:form.Invoke(Action(work))
        else:work()
        if 'error' in result:raise result['error']
        return result.get('value')

    def hide(self):
        def work(_):
            if self.marker:self.marker.hide()
        try:self._invoke(work)
        except Exception:pass

    def _topology(self):
        from capability_lab import observe_cursor_monitors
        from global_proprioception import normalize_monitors
        observation=observe_cursor_monitors()
        if observation.get('interactive_desktop_verified') is not True:
            raise RuntimeError('Interactive desktop unavailable')
        monitors=normalize_monitors(observation.get('monitors',[]))
        if not monitors:raise RuntimeError('Monitor topology unavailable')
        return monitors

    def _rects(self):
        return [tuple(m['rect']) for m in self._topology()]

    def run(self,gesture,distance,position,cancel,deadline):
        if not self.lock.acquire(blocking=False):return {'status':'BUSY','trajectory':[]}
        done=threading.Event();state={'trajectory':[],'status':'PENDING'}
        try:
            def start(form):
                from System.Windows.Forms import Timer
                import win32api
                if cancel.is_set() or time.monotonic()>=deadline:
                    state['status']='CANCELLED';done.set();return
                if self.job is not None:
                    state['status']='BUSY';done.set();return
                origin=position if position is not None else self.position
                if gesture in ('monitor','point'):
                    from monitor_navigation import plan_monitor_path,plan_point_path
                    monitors=self._topology()
                    points,target=(plan_monitor_path(monitors,origin,distance) if gesture=='monitor'
                                   else plan_point_path(monitors,origin,distance))
                    state['target_monitor']=target
                    state['expected_position']=points[-1]
                else:
                    points=desktop_path(self._rects(),origin,gesture,distance)
                if self.marker is None:self.marker=DesktopMarker()
                if not self.hooked:
                    def close(*_):
                        if self.job:
                            self.job.Stop();self.job.Dispose();self.job=None
                        if self.marker:self.marker.close()
                        active=getattr(self,'active_completion',None)
                        if active:
                            active[0]['status']='HOST_CLOSED';active[1].set()
                    form.FormClosed+=close;self.hooked=True
                self.active_completion=(state,done)
                timer=Timer();timer.Interval=16;self.job=timer
                index=[0]
                def finish(status):
                    timer.Stop();timer.Dispose();self.job=None
                    self.active_completion=None
                    state['status']=status;done.set()
                def tick(*_):
                    try:
                        if cancel.is_set() or time.monotonic()>=deadline:
                            finish('CANCELLED');return
                        point=points[index[0]]
                        handle=win32api.MonitorFromPoint(point,0)
                        if not handle:
                            finish('MONITOR_CHANGED');return
                        if gesture in ('monitor','point'):
                            info=win32api.GetMonitorInfo(handle)
                            if not any(info.get('Device')==m['id'] and tuple(info['Monitor'])==tuple(m['rect']) for m in monitors):
                                finish('MONITOR_CHANGED');return
                            if index[0]==len(points)-1 and info.get('Device')!=target['id']:
                                finish('MONITOR_CHANGED');return
                        observed=self.marker.move(point)
                        if observed!=point:
                            finish('POSITION_UNCONFIRMED');return
                        self.position=observed;state['trajectory'].append(observed);index[0]+=1
                        if self.on_observed is not None:
                            try:self.on_observed(observed)
                            except Exception:pass
                        if index[0]>=len(points):finish('PATH_OBSERVED')
                    except Exception:finish('UNAVAILABLE')
                timer.Tick+=tick;timer.Start()
            self._invoke(start)
            while not done.wait(.025):
                if time.monotonic()>=deadline or cancel.is_set():
                    # Cancel token is checked before every native move.
                    cancel.set();break
            return {**state,'status':state['status'] if done.is_set() else 'CANCELLED',
                    'trajectory':list(state['trajectory'])}
        except (ValueError,RuntimeError,OSError,ImportError) as exc:
            return {'status':'TARGET_REQUIRED' if isinstance(exc,ValueError) else 'UNAVAILABLE',
                    'trajectory':list(state['trajectory']),'error':str(exc)[:160]}
        finally:self.lock.release()
