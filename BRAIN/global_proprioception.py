"""Cognitive.2.6: read-only spatial/body state, independent of a browser or LLM.

Only the latest observations are retained in RAM; no screenshots, keyboard
logging, human trajectory archive, or physical input. Monitor assignment uses
one Win32 screen coordinate space; browser projections remain labeled.
"""
import copy
import threading
import time


def _point(value):
    return tuple(value) if isinstance(value,(tuple,list)) and len(value)==2 and all(type(v) is int for v in value) else None


def _rect(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4 or any(type(v) is not int for v in value):return None
    return tuple(value) if value[0]<value[2] and value[1]<value[3] else None


def monitor_for(point,monitors):
    if _point(point) is None:return None
    x,y=point
    matches=[m for m in monitors if m['rect'][0]<=x<m['rect'][2] and m['rect'][1]<=y<m['rect'][3]]
    return matches[0] if len(matches)==1 else None


def normalize_monitors(rows):
    monitors=[];seen=set()
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict):continue
        rect=_rect(row.get('monitor_rect'));device=row.get('device')
        if not rect or not isinstance(device,str) or not device or device in seen:continue
        seen.add(device);dpi=_point(row.get('dpi'))
        monitors.append({'id':device,'rect':rect,'work_rect':_rect(row.get('work_rect')),
            'size':[rect[2]-rect[0],rect[3]-rect[1]],
            'primary':rect[0]<=0<rect[2] and rect[1]<=0<rect[3],
            'dpi_reported':list(dpi) if dpi and min(dpi)>0 else None,
            'dpi_source':row.get('dpi_source') if dpi and min(dpi)>0 else 'UNKNOWN'})
    return sorted(monitors,key=lambda m:(not m['primary'],m['id']))


def native_topology():
    from capability_lab import observe_cursor_monitors
    result=observe_cursor_monitors()
    # GetDpiForMonitor is awareness-dependent. Report API value, not a
    # guarantee of physical pixel scaling or a calibrated CSS conversion.
    try:
        import ctypes as C
        from ctypes import wintypes as W
        sh=C.WinDLL('shcore')
        get=sh.GetDpiForMonitor
        get.argtypes=[W.HANDLE,C.c_int,C.POINTER(W.UINT),C.POINTER(W.UINT)]
        get.restype=C.c_long
        for row in result.get('monitors',[]):
            x,y=W.UINT(),W.UINT()
            if get(W.HANDLE(row['handle']),0,C.byref(x),C.byref(y))==0:
                row['dpi']=(x.value,y.value)
                row['dpi_source']='GetDpiForMonitor(EFFECTIVE; awareness-dependent)'
    except (OSError,AttributeError,KeyError,TypeError,ValueError):pass
    return result


def native_human():
    import win32api
    result={'position':tuple(win32api.GetCursorPos())}
    # Foreground identity is not a hit-test, user's intention, or agent focus.
    try:
        import win32gui,win32process
        hwnd=win32gui.GetForegroundWindow()
        if hwnd:
            _,pid=win32process.GetWindowThreadProcessId(hwnd)
            result['foreground']={'hwnd':int(hwnd),'pid':int(pid)}
    except Exception:pass
    return result


class GlobalProprioception:
    """One bounded registry; human_0 is observed, agent_0 is owned.

    Other effector identities can be registered later, but no second agent
    mouse or keyboard is claimed merely because the registry is extensible.
    """
    def __init__(self,*,topology_reader=native_topology,human_reader=native_human,clock=time.monotonic):
        self.topology_reader=topology_reader;self.human_reader=human_reader;self.clock=clock
        self._lock=threading.RLock();self._sample_lock=threading.Lock()
        self._stop=threading.Event();self._thread=None
        self._monitors=[];self._topology_at=None;self._interactive=False
        self._session=None;self._desktop=None;self._epoch=0
        self._foreground=None;self._human=None;self._agent=None
        self._sample_at=None;self._last_error=None
        self._last_topology_attempt=None;self._idle_samples=0

    def _state(self,previous,position,now,*,source,space='WIN32_SCREEN',local=None,adapter=None):
        velocity=None
        if previous and previous.get('position') is not None and position is not None and previous['space']==space:
            dt=now-previous['at']
            if 0.005<=dt<=2 and previous.get('adapter')==adapter and previous.get('epoch')==self._epoch:
                velocity=[round((position[i]-previous['position'][i])/dt,1) for i in (0,1)]
        return {'position':position,'at':now,'velocity_px_s':velocity,'source':source,'space':space,
                'adapter':adapter,'local_position':local,'epoch':self._epoch}

    def sample(self,*,force=False):
        if not self._sample_lock.acquire(blocking=False):return self.snapshot()
        try:
            now=self.clock()
            with self._lock:
                refresh=force or self._last_topology_attempt is None or now-self._last_topology_attempt>=2
                if refresh:self._last_topology_attempt=now
            if refresh:
                try:
                    raw=self.topology_reader()
                    monitors=normalize_monitors(raw.get('monitors',[]))
                    interactive=raw.get('interactive_desktop_verified') is True
                    session=raw.get('session_id');desktop=raw.get('desktop')
                    # Do not reuse topology from a different session/desktop.
                    with self._lock:
                        if (monitors,interactive,session,desktop)!=(self._monitors,self._interactive,self._session,self._desktop):
                            self._epoch+=1
                        self._monitors=monitors;self._interactive=interactive;self._session=session;self._desktop=desktop
                        self._topology_at=self.clock();self._last_error=None
                except Exception as exc:
                    with self._lock:
                        self._epoch+=1;self._monitors=[];self._interactive=False
                        self._session=None;self._desktop=None;self._topology_at=None;self._last_error=type(exc).__name__
            with self._lock:allowed=self._interactive and bool(self._monitors)
            try:
                raw=self.human_reader() if allowed else {}
                point=_point(raw.get('position'))
                now=self.clock()
                with self._lock:
                    old=self._human
                    self._human=self._state(old,point,now,source='GetCursorPos') if point is not None else None
                    self._foreground=raw.get('foreground') if point is not None else None
                    self._idle_samples=self._idle_samples+1 if old and point is not None and old['position']==point else 0
                    self._sample_at=now
                    if allowed and point is None:self._last_error='CURSOR_UNAVAILABLE'
                    elif allowed:self._last_error=None
            except Exception as exc:
                with self._lock:
                    self._human=None;self._foreground=None;self._sample_at=self.clock();self._last_error=type(exc).__name__
            return self.snapshot()
        finally:self._sample_lock.release()

    def record_agent(self,position,*,adapter,local=None):
        """Called only from the owned motor's observed receipts, never a plan."""
        point=_point(position);local=_point(local)
        if adapter not in ('WINDOWS_VISUAL','CHROMIUM_CDP'):return
        if point is None and local is None:return
        with self._lock:
            source='GetWindowRect' if adapter=='WINDOWS_VISUAL' else 'DOM_MARKER_PROJECTION'
            now=self.clock()
            # Completion may repeat the final measured frame immediately; do
            # not replace its velocity with a zero-duration duplicate receipt.
            if (self._agent and self._agent['adapter']==adapter and self._agent['position']==point
                    and self._agent['local_position']==local and self._agent['epoch']==self._epoch
                    and 0<=now-self._agent['at']<.05):return
            self._agent=self._state(self._agent,point,now,source=source,
                space='WIN32_SCREEN' if point is not None else 'BROWSER_CSS_VIEWPORT',
                local=local,adapter=adapter)

    def snapshot(self):
        with self._lock:
            now=self.clock()
            topo_age=None if self._topology_at is None else max(0,now-self._topology_at)
            topology_current=self._interactive and topo_age is not None and topo_age<=4 and bool(self._monitors)
            def cursor(identity,state,owned):
                value={'id':identity,'owner':'BRAINNET' if owned else 'HUMAN',
                       'control':'OWNED_LOGICAL' if owned else 'OBSERVED_ONLY',
                       'position':None,'monitor_id':None,'monitor_local':None,'velocity_px_s':None,
                       'status':'NOT_OBSERVED','button_state':'UNKNOWN'}
                if state is None:return value
                age=max(0,now-state['at'])
                point=state['position']
                same_geometry=state['epoch']==self._epoch
                monitor=monitor_for(point,self._monitors) if topology_current and same_geometry else None
                value.update(position=point,coordinate_space=state['space'],source=state['source'],
                    adapter=state['adapter'],local_position=state['local_position'],age_ms=round(age*1000),
                    monitor_id=monitor['id'] if monitor else None,
                    monitor_local=[point[0]-monitor['rect'][0],point[1]-monitor['rect'][1]] if monitor else None,
                    velocity_px_s=state['velocity_px_s'] if age<=.8 and same_geometry else None,
                    status=('LAST_OBSERVED' if owned else 'OBSERVED') if same_geometry else 'GEOMETRY_CHANGED',
                    marker_visibility='NOT_REVALIDATED' if owned else 'NOT_APPLICABLE')
                if not owned and (age>1.5 or not topology_current):
                    value.update(status='STALE',monitor_id=None,monitor_local=None,velocity_px_s=None)
                if owned and not topology_current:value['status']='TOPOLOGY_UNCONFIRMED'
                return value
            return copy.deepcopy({'status':'OBSERVED' if topology_current else 'UNAVAILABLE',
                'coordinate_space':'WIN32_SCREEN','topology_epoch':self._epoch,
                'interactive_desktop_verified':bool(topology_current),'topology_age_ms':None if topo_age is None else round(topo_age*1000),
                'monitors':self._monitors,'cursors':[cursor('human_0',self._human,False),cursor('agent_0',self._agent,True)],
                'foreground_window':self._foreground if topology_current and self._sample_at is not None and now-self._sample_at<=1.5 else None,
                'sampling':'PASSIVE_RAM_ONLY','worker_running':bool(self._thread and self._thread.is_alive()),
                'keyboard_effectors':[],'last_error':self._last_error})

    def planner_hint(self):
        """Read the existing registry, without coordinates or native sampling.

        A stored marker position is not evidence that it is still visible,
        and a browser-local position is not a global screen projection.
        """
        s=self.snapshot()
        agent=next((r for r in s['cursors'] if r['id']=='agent_0'),{})
        human=next((r for r in s['cursors'] if r['id']=='human_0'),{})
        return {'topology':s['status'],'monitor_count':len(s['monitors']) if s['status']=='OBSERVED' else None,
                'agent_status':agent.get('status','NOT_OBSERVED'),
                'agent_adapter':agent.get('adapter'),
                'agent_coordinate_space':agent.get('coordinate_space'),
                'agent_monitor_assignment_available':bool(agent.get('monitor_id')),
                'human_status':human.get('status','NOT_OBSERVED'),
                'marker_visibility_verified':False,'page_effect_verified':False,
                'requires_revalidation':True,'action_authorized':False}

    def _loop(self):
        while not self._stop.is_set():
            self.sample()
            with self._lock:delay=.75 if self._idle_samples>=8 else .25
            if self._stop.wait(delay):break

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():return False
            self._stop.clear()
            self._thread=threading.Thread(target=self._loop,name='BrainnetProprioception',daemon=True)
            self._thread.start()
            return True

    def stop(self):
        self._stop.set()
        with self._lock:thread=self._thread
        if thread and thread is not threading.current_thread():thread.join(timeout=2)
        return not thread or not thread.is_alive()


def diagnostic_intent(text):
    import re
    from own_cursor import fold
    if not isinstance(text,str) or len(text)>180:return False
    s=fold(text).rstrip('?')
    return s in ('/propriocepcao','/cursores','/monitores','onde esta meu mouse','onde esta seu mouse',
                 'onde esta o cursor da brainnet','em qual monitor esta cada mouse','em qual monitor esta cada cursor',
                 'quais monitores voce ve','quantos monitores tenho') or bool(re.fullmatch(
        r'(?:em qual|em que) monitor esta (?:(?:o )?(?:meu|seu|seu proprio) (?:mouse|cursor)|o (?:mouse|cursor) da brainnet)',s))


def describe(snapshot):
    from monitor_navigation import monitor_label
    lines=['Propriocepção global — somente leitura.']
    if snapshot['status']!='OBSERVED':
        lines.append('Topologia do desktop ainda não confirmada; não vou inferir monitores.')
    else:
        lines.append(f"Monitores observados: {len(snapshot['monitors'])}.")
        for m in snapshot['monitors']:
            dpi=f"; DPI reportado {m['dpi_reported']}" if m['dpi_reported'] else '; DPI não observado'
            lines.append(f"{monitor_label(m)} [{m['id']}]: {m['size'][0]} × {m['size'][1]}, limites {m['rect']}{dpi}.")
    for c in snapshot['cursors']:
        name='Seu cursor' if c['id']=='human_0' else 'Meu cursor'
        if c['position'] is None:
            lines.append(f"{name}: posição global não observada.")
        else:
            m=next((m for m in snapshot['monitors'] if m['id']==c['monitor_id']),None)
            lines.append(f"{name} ({c['id']}): {c['position']}; {monitor_label(m) if m else 'monitor não confirmado'}; estado {c['status']}.")
    return '\n'.join(lines)
