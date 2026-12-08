"""In-memory perceptual present: independently sampled, versioned sensor evidence.
No inference, persistence, screenshots, native input or authorization."""
from copy import deepcopy
import math
import os
import threading
import time


def read_spatial():
    import win32gui, win32api
    from capability_lab import observe_physical_cursor
    cursor=observe_physical_cursor()
    monitors=[]
    errors=[]
    for handle,_,_ in win32api.EnumDisplayMonitors():
        try:
            info=win32api.GetMonitorInfo(handle)
            mode=win32api.EnumDisplaySettingsEx(info['Device'],-1,0)
            x,y=int(mode.Position_x),int(mode.Position_y)
            w,h=int(mode.PelsWidth),int(mode.PelsHeight)
            if w<=0 or h<=0:
                raise ValueError('invalid display mode')
            monitors.append({'device':info['Device'],'rect':(x,y,x+w,y+h),
                             'primary':bool(info.get('Flags',0)&1),'dpi':'UNKNOWN'})
        except Exception as exc:
            errors.append(type(exc).__name__)
    p=cursor.get('cursor')
    matches=[m['device'] for m in monitors if p and m['rect'][0]<=p[0]<m['rect'][2] and m['rect'][1]<=p[1]<m['rect'][3]]
    return {'foreground':int(win32gui.GetForegroundWindow() or 0),
            'cursor':cursor,'monitors':monitors,'cursor_monitor':matches[0] if len(matches)==1 else None,
            'monitor_errors':errors,'monitor_status':'OBSERVED' if monitors and not errors else 'PARTIAL' if monitors else 'UNAVAILABLE'}


def read_foreground_display():
    """One fresh Windows binding: HWND/PID and the OS-selected monitor.

    MONITOR_DEFAULTTONULL avoids selecting a nearest display for an
    off-screen window. Use physical mode geometry rather than logical DPI.
    No capture, input, persistent state or fallback to DISPLAY1.
    """
    try:
        import win32gui, win32api, win32process
        from monitor_navigation import monitor_number
        hwnd=int(win32gui.GetForegroundWindow() or 0)
        if not hwnd or not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):return None
        pid=int(win32process.GetWindowThreadProcessId(hwnd)[1])
        monitor=win32api.MonitorFromWindow(hwnd,0)
        if not monitor:return None
        device=win32api.GetMonitorInfo(monitor)['Device']
        number=monitor_number(device)
        mode=win32api.EnumDisplaySettingsEx(device,-1,0)
        x,y,w,h=int(mode.Position_x),int(mode.Position_y),int(mode.PelsWidth),int(mode.PelsHeight)
        if number is None or pid<=0 or w<=0 or h<=0:return None
        if (int(win32gui.GetForegroundWindow() or 0)!=hwnd
                or int(win32process.GetWindowThreadProcessId(hwnd)[1])!=pid
                or win32api.MonitorFromWindow(hwnd,0)!=monitor
                or win32gui.IsIconic(hwnd)):return None
        return {'hwnd':hwnd,'pid':pid,'device':device,'number':number,'rect':(x,y,x+w,y+h)}
    except Exception:
        return None


def read_windows():
    import win32gui, psutil
    from collections import Counter
    from uia_chat_readonly import inspect_window
    from app_identity import observed_labels
    windows=[]
    errors=Counter()
    visible=0
    rejected=0
    truncated=False
    def visit(hwnd,_):
        nonlocal visible,rejected,truncated
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            visible+=1
            if len(windows)>=256:
                truncated=True
                return True
            identity=inspect_window(hwnd)
            if identity is None:
                rejected+=1
                return True
            proc=psutil.Process(identity['pid'])
            if proc.create_time()!=identity['started']:
                rejected+=1
                return True
            # A missing placement property must not discard an otherwise valid window.
            try:
                placement=win32gui.GetWindowPlacement(hwnd)
                show=placement[1]
                minimized=show in (2,6,7)
                maximized=show==3
            except Exception as exc:
                errors['placement:'+type(exc).__name__]+=1
                minimized=None
                maximized=None
            labels=observed_labels(proc)
            if proc.create_time()!=identity['started']:
                rejected+=1
                return True
            windows.append({**identity,'app':proc.name(),'product_labels':labels,
                'minimized':minimized,'maximized':maximized,
                'owned':identity['pid']==os.getpid(),
                'z_index':len(windows)})
        except Exception as exc:
            errors['window:'+type(exc).__name__]+=1
        return True
    win32gui.EnumWindows(visit,None)
    return {'windows':windows,'errors':dict(errors),'visible_candidates':visible,
            'rejected':rejected,'truncated':truncated,
            'status':'PARTIAL' if windows and (errors or truncated) else 'OBSERVED' if windows else 'UNAVAILABLE'}


class PerceptualPresent:
    """Latest evidence per channel; timestamps describe acquisition intervals, not simultaneity."""
    def __init__(self, eye, *, spatial=read_spatial, windows=read_windows, clock=time.monotonic, on_sample=None):
        self.eye=eye
        self.clock=clock
        self.on_sample=on_sample
        self.readers={'spatial':spatial,'windows':windows,'uia':self._read_uia}
        self.intervals={'spatial':.12,'windows':.65,'uia':1.5}
        self.max_age={'spatial':.6,'windows':2.0,'uia':4.0}
        self._lock=threading.RLock()
        self._lifecycle_lock=threading.Lock()
        self._stop=threading.Event()
        self._threads=[]
        self._channels={}
        self._version=0
        self._last_external=None
        self._focus_changed_at=None

    def _read_uia(self):
        # Peripheral UIA reads geometry/types only, not names, document contents or values.
        from collections import Counter
        import win32gui
        from uia_chat_readonly import inspect_window
        hwnd=win32gui.GetForegroundWindow()
        if not hwnd:
            return {'status':'FOCUS_TRANSITION'}
        before=inspect_window(hwnd)
        if not before or before['pid']==os.getpid():
            return {'status':'NO_EXTERNAL_FOREGROUND'}
        rows=self.eye.scan_uia_properties(hwnd,max_controls=300,max_depth=16,include_sensitive=False)
        after=inspect_window(hwnd)
        if before!=after or win32gui.GetForegroundWindow()!=hwnd:
            return {'status':'CONTEXT_CHANGED'}
        types=Counter(str(row.get('control_type') or 'unknown') for row in rows)
        return {'status':('PARTIAL' if len(rows)>=300 else 'OBSERVED') if rows else 'UNAVAILABLE','window':before,
                'count':len(rows),'types':dict(types),'truncated':len(rows)>=300}

    def publish(self, name, value, started, ended, *, status='OBSERVED'):
        if (name not in self.intervals or type(started) not in (int,float)
                or type(ended) not in (int,float) or not math.isfinite(started)
                or not math.isfinite(ended) or ended<started):
            raise ValueError('invalid sensor sample')
        with self._lock:
            if self._stop.is_set():
                return False
            previous=self._channels.get(name)
            if previous and ended<previous['ended']:
                return False
            if name=='spatial' and previous is not None:
                old_focus=(previous['value'].get('foreground') if previous['status']=='OBSERVED'
                           and isinstance(previous['value'],dict) else None)
                new_focus=(value.get('foreground') if status=='OBSERVED'
                           and isinstance(value,dict) else None)
                # Returning to a prior HWND does not revive evidence acquired
                # before an observed focus transition or a gap in observation.
                if (old_focus!=new_focus or previous['status']!=status
                        or ended-previous['ended']>self.max_age['spatial']):
                    self._focus_changed_at=ended
            self._version+=1
            self._channels[name]={'status':status,'started':started,'ended':ended,
                                  'version':self._version,'value':deepcopy(value)}
            spatial=self._channels.get('spatial',{})
            windows=self._channels.get('windows',{})
            if (spatial.get('status')=='OBSERVED' and windows.get('status') in ('OBSERVED','PARTIAL')
                    and 0<=self.clock()-spatial.get('ended',0)<=self.max_age['spatial']
                    and 0<=self.clock()-windows.get('ended',0)<=self.max_age['windows']):
                focus=spatial['value'].get('foreground')
                match=[w for w in windows['value'].get('windows',[]) if w['hwnd']==focus and not w['owned']]
                if len(match)==1:
                    self._last_external=deepcopy(match[0])
        if self.on_sample is not None:
            try:self.on_sample(name,status,started,ended)
            except Exception:pass  # telemetry never changes the sensor result
        return True

    def _loop(self,name):
        while not self._stop.is_set():
            started=self.clock()
            try:
                value=self.readers[name]()
                self.publish(name,value,started,self.clock(),status=value.get('status','OBSERVED'))
            except Exception as exc:
                self.publish(name,{'error':type(exc).__name__},started,self.clock(),status='UNAVAILABLE')
            self._stop.wait(self.intervals[name])

    def start(self):
        with self._lifecycle_lock:
            if any(t.is_alive() for t in self._threads):
                return
            with self._lock:
                self._channels.clear()
                self._last_external=None
                self._focus_changed_at=None
                self._version+=1
                self._stop.clear()
            self._threads=[threading.Thread(target=self._loop,args=(name,),name='brainnet-present-'+name,daemon=True)
                           for name in self.readers]
            for worker in self._threads:
                worker.start()

    def stop(self, timeout=2):
        with self._lifecycle_lock:
            with self._lock:
                self._stop.set()
                self._channels.clear()
                self._last_external=None
                self._focus_changed_at=None
                self._version+=1
            end=time.monotonic()+timeout
            for worker in self._threads:
                worker.join(max(0,end-time.monotonic()))
            return not any(worker.is_alive() for worker in self._threads)

    def snapshot(self):
        now=self.clock()
        with self._lock:
            channels=deepcopy(self._channels)
            last=deepcopy(self._last_external)
            version=self._version
            focus_changed_at=self._focus_changed_at
        for name in self.intervals:
            channel=channels.get(name)
            if channel is None:
                channels[name]={'status':'UNAVAILABLE','age_ms':None,'value':None}
                continue
            age=now-channel['ended']
            channel['age_ms']=round(max(0,age)*1000,1)
            if age<0 or age>self.max_age[name]:
                channel['status']='STALE'
        spatial=channels['spatial']
        window_sample=channels['windows']
        foreground=spatial['value'].get('foreground') if spatial['status']=='OBSERVED' else None
        windows=window_sample['value'].get('windows',[]) if window_sample['status'] in ('OBSERVED','PARTIAL') else []
        live_external=next((w for w in windows if w['hwnd']==foreground and not w['owned']),None)
        # Last external is context only and must still be in the live inventory.
        if last is not None:
            last=next((w for w in windows if (w['hwnd'],w['pid'],w['started'])==
                       (last['hwnd'],last['pid'],last['started']) and not w['minimized']),None)
        uia=channels['uia']
        if uia['status'] in ('OBSERVED','PARTIAL'):
            uia_window=uia['value'].get('window')
            if not uia_window:
                uia['status']=uia['value'].get('status','UNAVAILABLE')
            elif (focus_changed_at is not None and uia['started']<=focus_changed_at):
                uia['status']='CONTEXT_CHANGED'
            elif uia_window.get('hwnd')!=foreground or not any((w['hwnd'],w['pid'],w['started'])==(uia_window['hwnd'],uia_window['pid'],uia_window['started']) for w in windows):
                uia['status']='CONTEXT_CHANGED'
        return {'version':version,'at':now,'foreground':foreground,
                'focus_state':'TRANSITION' if foreground==0 else 'UNKNOWN' if foreground is None else 'OBSERVED',
                'windows':windows,'external_foreground':live_external,'last_external':last,
                'channels':channels,'action_authorized':False}

    def observation_receipt(self):
        """Metadata-only view of the existing present; never captures or grants authority.

        Acquisition timestamps share this instance's monotonic clock, not wall time.
        A receipt is not a memory admission, semantic concept or proof of simultaneity.
        Consumers must honor each channel's status and revalidate before any effect.
        """
        snapshot = self.snapshot()
        channels = {}
        for name, sample in snapshot['channels'].items():
            channels[name] = {
                'status': sample['status'],
                'version': sample.get('version'),
                'started': sample.get('started'),
                'ended': sample.get('ended'),
                'age_ms': sample.get('age_ms'),
            }
        return {
            'schema': 'brainnet.perceptual_present.receipt.v1',
            'clock': 'monotonic_session',
            'version': snapshot['version'],
            'at': snapshot['at'],
            'channels': channels,
            'focus_state': snapshot['focus_state'],
            'action_authorized': False,
            'requires_revalidation': True,
        }


def describe_monitor(snapshot, number):
    """Describe observed window inventory, not pixels or window contents."""
    channels=snapshot.get('channels',{})
    spatial=channels.get('spatial',{})
    inventory=channels.get('windows',{})
    if spatial.get('status')!='OBSERVED' or inventory.get('status') not in ('OBSERVED','PARTIAL'):
        return {'status':'UNAVAILABLE','reply':'Inventário ou geometria do monitor indisponível.'}
    data=spatial.get('value') or {}
    matches=[m for m in data.get('monitors',[]) if str(m.get('device','')).upper().endswith('DISPLAY'+str(number))]
    if len(matches)!=1:
        return {'status':'UNAVAILABLE','reply':f'DISPLAY{number} não identificado unicamente.'}
    monitor=matches[0]
    left,top,right,bottom=monitor['rect']
    windows=[]
    for w in snapshot.get('windows',[]):
        if w.get('minimized') is not False:
            continue
        x0,y0,x1,y1=w['rect']
        width=min(right,x1)-max(left,x0)
        height=min(bottom,y1)-max(top,y0)
        if width<32 or height<32:
            continue
        windows.append((w,width*height))
    windows.sort(key=lambda x:x[0]['z_index'])
    lines=[f'DISPLAY{number}: {right-left} × {bottom-top}; região física {monitor["rect"]}.']
    if data.get('cursor_monitor')==monitor['device']:
        lines.append(f'Cursor neste monitor: {data.get("cursor",{}).get("cursor")}.')
    lines.append('Janelas com geometria sobreposta ao monitor (ordem Z observada; podem estar encobertas):')
    for w,_ in windows[:20]:
        lines.append(f'{w["app"]} | HWND {w["hwnd"]}' + (' | foco' if w['hwnd']==snapshot.get('foreground') else ''))
    if not windows:
        lines.append('Nenhuma janela elegível encontrada no inventário.')
    lines.append('Conteúdo visual e oclusão não inspecionados.')
    return {'status':'OBSERVED','reply':'\n'.join(lines)}


def describe_focus(snapshot):
    """Report current foreground from fresh sensor evidence, not pixels."""
    spatial = snapshot.get('channels', {}).get('spatial', {})
    if spatial.get('status') != 'OBSERVED' or snapshot.get('focus_state') != 'OBSERVED':
        return {'status':'UNAVAILABLE', 'reply':'Foco atual não confirmado pelo sensor.', 'dispatched':False}
    hwnd = snapshot.get('foreground')
    if not hwnd:
        return {'status':'UNAVAILABLE', 'reply':'Nenhuma janela em foco confirmada.', 'dispatched':False}
    inventory = snapshot.get('channels', {}).get('windows', {})
    if inventory.get('status') not in ('OBSERVED','PARTIAL'):
        return {'status':'PARTIAL', 'reply':f'Janela em foco: HWND {hwnd}; aplicativo não confirmado.', 'dispatched':False}
    matches = [w for w in snapshot.get('windows', []) if w.get('hwnd') == hwnd]
    if len(matches) != 1 or not matches[0].get('app'):
        return {'status':'PARTIAL', 'reply':f'Janela em foco: HWND {hwnd}; aplicativo não confirmado.', 'dispatched':False}
    w = matches[0]
    return {'status':'OBSERVED', 'reply':f"Foco observado: {w['app']} | HWND {hwnd} | PID {w.get('pid','?')}. Conteúdo visual não inspecionado.", 'dispatched':False}
