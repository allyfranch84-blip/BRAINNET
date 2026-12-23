"""A single independent, nonactivating, click-through Windows screen marker.

All window creation, movement and destruction run on the trusted GUI thread.
This is a visual motor effector; it does not inject input into other apps.
"""
import ctypes as C
from ctypes import wintypes as W
import threading
import time
from own_cursor import plan_desktop_motion,contains
from browser_chat_overlay import NativeChatOverlay

SIZE=18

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
            draw.ellipse((1,1,16,16),fill=(37,99,235,255),outline=(186,230,253,255),width=1)
            draw.ellipse((4,3,12,11),fill=(56,189,248,255))
            draw.ellipse((5,4,8,7),fill=(224,250,255,255))
            self.image=image;self.faded=False
            try:self.present_image(image,left,top)
            except Exception:
                self.close();raise
        if getattr(self,'faded',False):
            self.present_image(self.image,left,top);self.faded=False
        # HWND_TOPMOST; SWP_NOACTIVATE | SWP_SHOWWINDOW. Never moves the OS cursor.
        if not self.u.SetWindowPos(self.hwnd,W.HWND(-1),left,top,SIZE,SIZE,0x10|0x40):
            raise OSError(C.get_last_error(),'SetWindowPos')
        rect=W.RECT()
        if not self.u.GetWindowRect(self.hwnd,C.byref(rect)) or not self.u.IsWindowVisible(self.hwnd):
            raise RuntimeError('Marker position unavailable')
        return (rect.left+SIZE//2,rect.top+SIZE//2)


    def dim(self,point):
        if self.hwnd and self.u.IsWindow(self.hwnd):
            image=self.image.copy()
            image.putalpha(image.getchannel('A').point(lambda a:a*55//100))
            self.present_image(image,point[0]-SIZE//2,point[1]-SIZE//2)
            self.faded=True

class DesktopOwnCursor:
    def __init__(self,window):
        self.window=window;self.marker=None;self.job=None;self.position=None;self.hooked=False
        self.lock=threading.Lock()
        self.on_observed=None;self.idle_timer=None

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

    def stop_idle(self):
        if self.idle_timer is not None:
            self.idle_timer.Stop();self.idle_timer.Dispose();self.idle_timer=None

    def schedule_idle(self):
        from System.Windows.Forms import Timer
        self.stop_idle()
        if not self.marker or self.position is None:return
        timer=Timer();self.idle_timer=timer;timer.Interval=8000
        phase=[0]
        def tick(*_):
            if self.idle_timer is not timer:return
            try:
                if phase[0]==0:
                    self.marker.dim(self.position);phase[0]=1
                    timer.Stop();timer.Interval=12000;timer.Start()
                else:
                    self.marker.hide();self.stop_idle()
            except Exception:self.stop_idle()
        timer.Tick+=tick;timer.Start()

    def hide(self):
        def work(_):
            self.stop_idle()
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
                if gesture in ('monitor','point','supervisor_test'):
                    from monitor_navigation import plan_monitor_path,plan_point_path,plan_owned_cursor_test
                    monitors=self._topology()
                    if gesture=='supervisor_test':
                        points,target=plan_owned_cursor_test(monitors,origin,2 if distance is None else distance)
                    else:
                        points,target=(plan_monitor_path(monitors,origin,distance) if gesture=='monitor'
                                       else plan_point_path(monitors,origin,distance))
                    state['target_monitor']=target
                    state['expected_position']=points[-1]
                else:
                    monitors=self._topology()
                    rects=[tuple(m['rect']) for m in monitors]
                    if gesture=='demonstration':
                        from own_cursor import replay_path
                        points,plan=replay_path(rects,distance),None
                    else:
                        points,plan=plan_desktop_motion(rects,origin,gesture,distance)
                    if plan is not None:state['motion_plan']=plan
                    if not points:
                        state['status']='GEOMETRY_LIMIT';done.set();return
                self.stop_idle()
                if self.marker is None:self.marker=DesktopMarker()
                if not self.hooked:
                    def close(*_):
                        self.stop_idle()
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
                    if self.position is not None:self.schedule_idle()
                def tick(*_):
                    try:
                        if cancel.is_set() or time.monotonic()>=deadline:
                            finish('CANCELLED');return
                        point=points[index[0]]
                        handle=win32api.MonitorFromPoint(point,0)
                        if not handle:
                            finish('MONITOR_CHANGED');return
                        info=win32api.GetMonitorInfo(handle)
                        if not any(info.get('Device')==m['id'] and tuple(info['Monitor'])==tuple(m['rect']) for m in monitors):
                            finish('MONITOR_CHANGED');return
                        if gesture in ('monitor','point','supervisor_test'):
                            if (gesture=='supervisor_test' or index[0]==len(points)-1) and info.get('Device')!=target['id']:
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


def _display_rect(d):
    x,y=d['left'],d['top']
    return x,y,x+d['width'],y+d['height']


def _window_at(d,point):
    from visual_attention import _monitor_window
    x,y=point
    u,v=(x-d['left']+.5)/d['width'],(y-d['top']+.5)/d['height']
    return _monitor_window(d,(u,v,u,v))


def _button_at(auto,d,point):
    """Return a live UIA element only inside the caller's COM scope."""
    window=_window_at(d,point)
    if not window:return None,None
    node=auto.ControlFromPoint(*point)
    for _ in range(6):
        if not node or node.ProcessId!=window[1] or node.IsPassword:return None,None
        if node.ControlTypeName=='ButtonControl':break
        node=node.GetParentControl()
    else:return None,None
    if not node.IsEnabled or node.IsOffscreen:return None,None
    r=node.BoundingRectangle
    rect=tuple(map(int,(r.left,r.top,r.right,r.bottom)))
    runtime=tuple(node.GetRuntimeId())
    name=' '.join((node.Name or '').split())
    if (not runtime or not contains(rect,point) or not contains(_display_rect(d),point)
            or _window_at(d,point)!=window):return None,None
    return (window,runtime,node.AutomationId,name,rect),node


def _find_button(bridge,auto,d,window,name=None,learned=None):
    if not window:return None
    rows=bridge._kernel.eye.scan_uia_properties(window[0],max_controls=800,max_depth=30,include_sensitive=True)
    matches=[]
    for row in rows:
        if (row.get('control_type')!='ButtonControl' or row.get('process_id')!=window[1]
                or not row.get('is_enabled') or row.get('is_offscreen') is not False
                or row.get('is_password') is not False or not row.get('runtime_id') or not row.get('rect')):continue
        label=' '.join((row.get('name') or '').split())
        runtime=tuple(row['runtime_id'])
        if learned:
            if (runtime,row.get('automation_id'),label)!=learned[1:4]:continue
        elif label.casefold()!=name.casefold():continue
        rect=tuple(row['rect'])
        point=((rect[0]+rect[2])//2,(rect[1]+rect[3])//2)
        if contains(_display_rect(d),point):
            matches.append(((window,runtime,row.get('automation_id'),label,rect),point))
    if len(matches)!=1:return None
    expected,point=matches[0]
    actual,_=_button_at(auto,d,point)
    return (actual,point) if actual==expected else None


def _record_gesture(auto,d,check):
    """Explicit, bounded demonstration. Never install hooks or sample keyboard keys."""
    import win32api
    rect=_display_rect(d)
    points=[]
    keys=(1,2,4)  # VK_LBUTTON, VK_RBUTTON, VK_MBUTTON
    def down():return [k for k in keys if win32api.GetAsyncKeyState(k)&0x8000]
    armed=False
    end=time.monotonic()+8
    while time.monotonic()<end:
        check()
        point=tuple(win32api.GetCursorPos())
        pressed=down()
        if not pressed:armed=True
        if not contains(rect,point):
            points.clear()
            if pressed and armed:return None
        elif armed:
            if not points or points[-1]!=point:points.append(point)
            if pressed:
                if len(pressed)!=1 or len(points)<2:return None
                button,_=_button_at(auto,d,point)
                if not button:return None
                n=min(120,len(points))
                samples=[points[round(i*(len(points)-1)/(n-1))] for i in range(n)]
                return button,pressed[0],tuple((x-point[0],y-point[1]) for x,y in samples)
        time.sleep(.02)
    return None


def mouse_command(bridge,text,budget,scope):
    """Bounded volatile demonstrations and one single-use proposal per workspace chat."""
    import re,secrets
    from execution_authority import require_action_allowed
    from visual_attention import preview_displays
    def reply(status,message,**extra):
        return dict(status=status,reply=message,logs=[],dispatched=False,semantic_learning_blocked=True) | extra
    if not isinstance(scope,str) or not scope:
        return reply('TARGET_REQUIRED','Abra uma conversa para usar demonstrações e botões.')
    lock=bridge.__dict__.setdefault('_mouse_lock',threading.Lock())
    if not lock.acquire(False):return reply('BUSY','Uma operação de cursor está em curso.')
    attempted=False
    try:
        budget.check_active()
        require_action_allowed('OWN_CURSOR_DEMONSTRATION')
        states=bridge.__dict__.setdefault('_mouse_sessions',{})
        if scope not in states and len(states)>=8:states.pop(next(iter(states)))
        state=states.setdefault(scope,{})
        pending=state.pop('pending',None)
        cmd=text.strip()
        if cmd.casefold()=='/mouse esquecer':
            learner=getattr(bridge,'_visual_mouse',None)
            if learner is not None:
                with learner.guard:learner.epoch+=1
            states.pop(scope,None)
            return reply('CLEARED','Demonstração e confirmação desta conversa apagadas.')
        if not bridge._kernel.get_foveal_attention().allow_capture:
            return reply('DENIED','Observação desativada.')
        confirm=re.fullmatch(r'/mouse confirmar ([a-f0-9]{10})',cmd)
        request=re.fullmatch(r'/mouse (ensinar|localizar|clicar) monitor ([1-9][0-9]?)(?: bot[ãa]o ([^\r\n]{1,96}))?',cmd,re.I)
        recall=re.fullmatch(r'/mouse (repetir|clicar aprendido)(?: ([1-9][0-9]{0,8}))?',cmd.casefold())
        learned_click=bool(recall and recall[1]=='clicar aprendido')
        if confirm:
            if not pending or pending[0]!=confirm[1] or time.monotonic()>=pending[1]:
                return reply('EXPIRED','Confirmação ausente, inválida ou vencida.')
            _,expires,d,expected,point=pending
        elif recall:
            demos=state.get('demos',{})
            index=int(recall[2]) if recall[2] else state.get('last')
            if index not in demos:return reply('TARGET_REQUIRED','Demonstração ausente nesta conversa.')
            if learned_click and index in state.get('auto',{}) and not recall[2]:
                return reply('TARGET_REQUIRED','Indique o número da demonstração automática para propor uma ativação.')
            d,(learned,key,offsets)=demos[index]
        elif request and (request[1].lower()=='ensinar')==(request[3] is None):
            displays=[x for x in preview_displays() if x['number']==int(request[2])]
            if len(displays)!=1:return reply('TARGET_REQUIRED','Monitor indisponível.')
            d=displays[0]
        else:return reply('TARGET_REQUIRED','Use /mouse ensinar monitor 1 ou /mouse localizar monitor 1 botão Nome.')
        def check():
            budget.check_active()
            if (bridge._active_workspace_chat!=scope or not bridge._kernel.get_foveal_attention().allow_capture):
                raise PermissionError('scope changed')
        def current():
            check()
            return d in preview_displays()
        def propose(expected,point):
            window,_,aid,label,_=expected
            token=secrets.token_hex(5)
            state['pending']=(token,time.monotonic()+30,d,expected,point)
            identity=(label or aid)[:96]
            return reply('AUTHORIZATION_REQUIRED',f'Botão “{identity}” em {window[3]}, monitor {d["number"]}, posição {point}. Para ativar uma vez em até 30 segundos, use /mouse confirmar {token}')
        changed=reply('TARGET_CHANGED','Não confirmei o mesmo botão visível nessa janela e monitor. Nenhuma ativação enviada.')
        if not current():return changed
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            if confirm:
                actual,node=_button_at(auto,d,point)
                if actual!=expected:return changed
                pattern=node.GetInvokePattern()
                if not pattern or not getattr(pattern,'pattern',None):return changed
                if not current() or _button_at(auto,d,point)[0]!=expected or time.monotonic()>=expires:return changed
                check()
                require_action_allowed('UIA_BUTTON_INVOKE')
                attempted=True
                ok=pattern.Invoke(waitTime=0)
                return reply('INVOKE_SENT' if ok else 'GOAL_UNVERIFIED',
                    'Ativação solicitada ao Windows. Efeito no aplicativo ainda não verificado.' if ok else
                    'Ativação tentada sem confirmação do Windows. Não repeti.',dispatched=True,goal_verified=False)
            if recall:
                if learned_click and key!=1:
                    return reply('TARGET_REQUIRED','A demonstração não usou o botão esquerdo. Não ativei o controle.')
                found=_find_button(bridge,auto,d,learned[0],learned=learned)
                if not found or not current():return changed
                if learned_click:
                    expected,point=found
                    if not expected[3] and not expected[2]:
                        return reply('TARGET_REQUIRED','O botão não possui nome nem identificador acessível.')
                    return propose(expected,point)
                demo=(_display_rect(d),found[1],offsets)
                result=bridge._move_desktop_cursor('demonstration',demo)
                if result.get('status')=='EFFECT_VERIFIED' and (not current() or _button_at(auto,d,found[1])[0]!=found[0]):
                    return reply('GOAL_UNVERIFIED','Trajeto percorrido, mas o botão mudou. Nenhum clique enviado.')
                return result
            if request[1].lower()=='ensinar':
                demo=_record_gesture(auto,d,check)
                if not demo or not current():
                    return reply('INCONCLUSIVE','Não confirmei deslocamento até um botão acessível em 8 segundos.')
                index=_remember_mouse(state,d,demo)
                side={1:'esquerdo',2:'direito',4:'central'}[demo[1]]
                return reply('OBSERVED_SAMPLE',f'Demonstração {index} em {demo[0][0][3]}. Memorizei {len(demo[2])} posições relativas e o botão {side} do mouse nesta conversa. /mouse repetir {index} refaz só o movimento.')
            name=' '.join(request[3].split())
            center=(d['left']+d['width']//2,d['top']+d['height']//2)
            window=_window_at(d,center)
            found=_find_button(bridge,auto,d,window,name=name)
            if not found or not current():return changed
            expected,point=found
            summary=f'Botão “{name}” em {window[3]}, monitor {d["number"]}, posição {point}.'
            if request[1].lower()=='localizar':return reply('OBSERVED',summary)
            return propose(expected,point)
    except Exception as exc:
        if attempted:return reply('GOAL_UNVERIFIED','Resultado da ativação incerto. Não repeti.',dispatched=True,goal_verified=False)
        return reply('UNAVAILABLE',f'Operação interrompida ({type(exc).__name__}).')
    finally:lock.release()


def _remember_mouse(state,display,demo,changed=None):
    """Merge similar examples only for the same live control and mouse button."""
    demos=state.setdefault('demos',{})
    stats=state.setdefault('auto',{})
    button,key,path=demo
    if changed is not None:
        for i in reversed(demos):
            d,(old,side,prior)=demos[i]
            if i not in stats or d!=display or side!=key or old[:4]!=button[:4]:continue
            if len(prior)!=len(path) or max(max(abs(x-u),abs(y-v)) for (x,y),(u,v) in zip(path,prior))>48:continue
            n,hits=stats[i]
            weight=min(n,7)
            merged=tuple((round((x+weight*u)/(1+weight)),round((y+weight*v)/(1+weight)))
                         for (x,y),(u,v) in zip(path,prior))
            if len(set(merged))<2:continue
            del demos[i]
            demos[i]=(display,(button,key,merged))
            stats[i]=(n+1,hits+int(changed))
            state['last']=i
            return i
    if len(demos)>=8:
        victim=next((i for i in demos if i in stats),None)
        if victim is None and changed is not None:return None
        if victim is None:victim=next(iter(demos))
        del demos[victim]
        stats.pop(victim,None)
    index=state['counter']=state.get('counter',0)+1
    state['last']=index
    demos[index]=(display,demo)
    if changed is not None:stats[index]=(1,int(changed))
    return index


def _local_change(before,after,display,point):
    x=(point[0]-display['left'])*32//display['width']
    y=(point[1]-display['top'])*18//display['height']
    return any(abs(before[j*32+i]-after[j*32+i])>=12
               for j in range(max(0,y-1),min(18,y+2)) for i in range(max(0,x-1),min(32,x+2)))


class VisualMouseLearning:
    """Read only. Frame-bound samples never grant input authority."""
    def __init__(self,bridge,manager):
        self.bridge=bridge
        self.manager=manager
        self.lock=bridge.__dict__.setdefault('_mouse_lock',threading.Lock())
        self.guard=threading.Lock()
        self.mode='preview'
        self.epoch=0
        self.thread=None
        self.status='WAITING'
        self.reset()

    def reset(self):
        self.context=None
        self.points=[]
        self.armed=False
        self.pending=None
        self.last_move=0.

    def configure(self,mode=None):
        with self.guard:
            if mode is not None:
                self.mode=mode
                worker=getattr(self.manager,'_continuous_vision',None)
                if worker is not None:
                    worker.motor_enabled=mode=='waves'
                    worker.motor_sample=None
                self.epoch+=1
                self.status='PAUSED' if mode=='paused' else 'WAITING'
            if self.mode!='paused' and (self.thread is None or not self.thread.is_alive()):
                self.thread=threading.Thread(target=self.run,name='brainnet-visual-mouse',daemon=True)
                self.thread.start()

    def snapshot(self):
        scope=getattr(self.bridge,'_active_workspace_chat',None)
        state=getattr(self.bridge,'_mouse_sessions',{}).get(scope,{})
        index=state.get('last')
        n,changes=state.get('auto',{}).get(index,(0,0))
        return dict(mode=self.mode,status=self.status if self.mode!='paused' else 'PAUSED',
                    index=index if n else None,samples=n,changes=changes)

    def source(self,now):
        if self.mode=='paused' or not self.manager.allow_capture:return None
        scope=getattr(self.bridge,'_active_workspace_chat',None)
        if not isinstance(scope,str) or not scope:return None
        p=self.manager.preview
        if p.session and p._active(p.session):
            sample=p.motor_sample
            if not sample or sample[0]!=p.session or now-sample[2]>.75:return None
        elif self.mode=='waves':
            worker=getattr(self.manager,'_continuous_vision',None)
            if worker is None:return None
            worker.motor_enabled=True
            sample=worker.motor_sample
            if not sample or worker._stop.is_set() or now-sample[2]>2.5:return None
        else:return None
        stream,d,at,grid=sample
        return (self.epoch,scope,stream,d),at,grid

    def step(self,auto,api,now):
        from visual_attention import preview_displays
        source=self.source(now)
        if not source or self.lock.locked():
            self.reset()
            self.status='WAITING' if getattr(self.bridge,'_active_workspace_chat',None) else 'NO_CHAT'
            return
        context,at,grid=source
        if self.context!=context:
            self.reset()
            self.context=context
        _,scope,_,d=context
        self.status='OBSERVING'
        point=tuple(api.GetCursorPos())
        if not contains(_display_rect(d),point):
            self.reset()
            self.status='OUTSIDE'
            return
        pressed=[k for k in (1,2,4) if api.GetAsyncKeyState(k)&0x8000]
        if self.pending:
            started,pos,demo,before=self.pending
            if now-started>3 or (pressed and self.armed):
                self.reset()
                return
            if not pressed:self.armed=True
            if pressed or at<started+.08:return
            self.pending=None
            if d not in preview_displays():return
            changed=_local_change(before,grid,d,pos)
            if not self.lock.acquire(False):return
            try:
                with self.guard:
                    live=self.source(time.monotonic())
                    if not live or live[0]!=context:return
                    states=self.bridge.__dict__.setdefault('_mouse_sessions',{})
                    if scope not in states and len(states)>=8:states.pop(next(iter(states)))
                    if _remember_mouse(states.setdefault(scope,{}),d,demo,changed) is None:
                        self.status='FULL'
            finally:self.lock.release()
            return
        if not pressed:self.armed=True
        if not self.armed:return
        if not self.points or self.points[-1]!=point:
            if now-self.last_move>1.2:self.points=[]
            self.points.append(point)
            self.points=self.points[-120:]
            self.last_move=now
        if not pressed:return
        self.armed=False
        points,self.points=self.points,[]
        if len(pressed)!=1 or len(points)<2 or now-self.last_move>1.2 or d not in preview_displays():return
        button,_=_button_at(auto,d,point)
        if not button:return
        offsets=tuple((x-point[0],y-point[1]) for x,y in
                      (points[round(i*(len(points)-1)/31)] for i in range(32)))
        self.pending=(now,point,(button,pressed[0],offsets),grid)

    def run(self):
        try:
            import uiautomation as auto
            import win32api
            with auto.UIAutomationInitializerInThread():
                while True:
                    with self.guard:
                        if self.mode=='paused' or (self.mode=='preview' and not self.manager.preview.session):
                            self.reset()
                            self.status='WAITING'
                            self.thread=None
                            return
                    try:self.step(auto,win32api,time.monotonic())
                    except Exception:
                        self.reset()
                        self.status='UNAVAILABLE'
                    time.sleep(.025 if self.context else .1)
        except Exception:self.status='UNAVAILABLE'
