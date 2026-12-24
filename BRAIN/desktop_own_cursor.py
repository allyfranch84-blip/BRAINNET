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


def _focus(auto,window):
    """Return the focused control identity, never its value or typed text."""
    try:
        node=auto.GetFocusedControl()
        if not node or node.IsPassword:return None
        runtime=tuple(node.GetRuntimeId())
        if not runtime:return None
        identity=(node.ProcessId,runtime)
        search=False
        if node.ProcessId==window[1] and node.ControlTypeName=='EditControl' and node.HasKeyboardFocus and not node.IsOffscreen:
            from control_affordance import function_candidates
            search='search' in function_candidates('textbox',node.Name)
            parent=node
            for _ in range(12):
                if not parent:break
                if parent.NativeWindowHandle==window[0]:return identity,search
                parent=parent.GetParentControl()
        return identity,False
    except Exception:return None


def _baseline(auto,node,button):
    from control_affordance import function_candidates
    functions=function_candidates('button',button[3])
    expansion=None
    if set(functions)&{'options','menu'}:
        try:expansion=node.GetExpandCollapsePattern().ExpandCollapseState
        except Exception:pass
    focus=_focus(auto,button[0]) if 'search' in functions else None
    return functions,expansion,focus


def _observed_effect(auto,d,point,button,baseline):
    if not baseline:return None
    functions,expansion,focus=baseline
    try:
        if _window_at(d,point)!=button[0]:return None
        if expansion==0:
            actual,node=_button_at(auto,d,point)
            if actual==button and node.GetExpandCollapsePattern().ExpandCollapseState==1:
                return 'menu_expanded'
        if focus and not focus[1]:
            after=_focus(auto,button[0])
            if after and after[1] and after[0]!=focus[0]:return 'search_focused'
    except Exception:pass
    return None


def _forecast_text(value):
    return {'menu_expanded':'abrir menu','search_focused':'dar foco à pesquisa',
            'unchanged':'sem mudança no controle'}.get(value,'incerta')


def _prediction(state,button,action,scene=None):
    """Small sliding transition table. Only compare the same live target and action."""
    rows=[]
    for e in state.get('interactions',()):
        if e['window']!=button[0] or e.get('action')!=action:continue
        if scene is not None and not _similar_scene(scene,e['before']):continue
        if e['target']!=button[1:]:
            # Reuse a prediction after translation only. Activation always checks the exact rect.
            if (scene is None or not button[1] or not button[2] or e['target'][:3]!=button[1:4]
                    or not 0<=time.monotonic()-e.get('observed',0)<=30):continue
            x,y,u,v=e['target'][-1]
            l,t,r,b=button[4]
            if (u-x,v-y)!=(r-l,b-t):continue
        rows.append(e)
    if rows and rows[-1].get('confounded'):return 'unknown'
    outcomes=[e['outcome'] for e in rows if e.get('outcome')
              and (action=='hover' or e.get('reviewed') or e['outcome']=='unchanged')][-5:]
    if outcomes[-2:]==['unchanged','unchanged']:return 'unchanged'
    if outcomes:
        from collections import Counter
        best,count=Counter(outcomes).most_common(1)[0]
        if count*2>len(outcomes):return best
        return 'unknown'
    if action=='hover':return 'unchanged'
    if action not in ('left','invoke'):return 'unknown'
    from control_affordance import function_candidates
    names=function_candidates('button',button[3])
    if 'search' in names:return 'search_focused'
    if {'options','menu'}.intersection(names):return 'menu_expanded'
    return 'unknown'


def _similar_scene(a,b):
    return bool(a and b and len(a)==len(b) and max(abs(x-y) for x,y in zip(a,b))<=12)


def _attribute(state,event,action,start,end,unchanged=False):
    button=(event['window'],*event['target'])
    event.update(action=action,started=start,observed=end)
    if 'prediction' not in event:event['prediction']=_prediction(state,button,action,event['before'])
    if not 0<end-start<=3:return
    effect=event['effect']
    if action=='hover':
        event['outcome']=effect or ('unchanged' if unchanged else None)
        return
    controls=[e for e in state['interactions'] if e.get('action')=='hover'
              and e['window']==button[0] and e['target']==button[1:]
              and 0<=start-e['observed']<=60 and _similar_scene(e['before'],event['before'])
              and e.get('outcome')]
    event['controls']=tuple(e['id'] for e in controls)
    event['confounded']=bool(effect and any(e['outcome']==effect for e in controls))
    if event['confounded']:return
    event['outcome']=effect or ('unchanged' if unchanged else None)
    event['mispredicted']=bool(event['outcome'] and event['prediction'] not in ('unknown',event['outcome']))
    event['reviewed']=bool(effect and controls and any(e['outcome']=='unchanged' for e in controls))


def _unchanged(auto,d,point,button,baseline):
    if not baseline:return False
    try:
        actual,node=_button_at(auto,d,point)
        if actual!=button:return False
        if baseline[1]==0:return node.GetExpandCollapsePattern().ExpandCollapseState==0
        if baseline[2] and not baseline[2][1]:return _focus(auto,button[0])==baseline[2]
    except Exception:pass
    return False


def _learn_effect(bridge,scope,event,crop):
    if (not event.get('effect') or event.get('outcome')!=event['effect'] or
            event.get('confounded') or crop is None or bridge._active_workspace_chat!=scope):return
    try:
        memory=bridge._get_kiwix_hmem()
        if memory is not None:
            if event.get('reviewed'):
                target=(event['window'],event['target'][0],event['target'][-1])
                event['student']=memory.ui_review(scope,crop,event['effect'],target)
            event['learned']=memory.ui_learn(scope,crop,event['effect'])
    except Exception:event['learned']=False


def _invoke_verified(bridge,auto,d,point,expected,scope,state,current,expires,budget,reply,changed):
    from execution_authority import require_action_allowed
    actual,node=_button_at(auto,d,point)
    if actual!=expected:return changed
    learner=getattr(bridge,'_visual_mouse',None)
    def sample():
        source=learner.source(time.monotonic()) if learner else None
        return source if source and source[0][-1]==d and source[0][1]==scope else None
    prior=sample()
    crop=_button_crop(learner.manager,d,expected,prior[1]) if prior else None
    movement=bridge._move_desktop_cursor('point',point)
    cursor=movement.get('own_cursor') or {}
    if (movement.get('status')!='EFFECT_VERIFIED' or tuple(cursor.get('after') or ())!=point
            or not cursor.get('window_position_verified')):
        return reply('GOAL_UNVERIFIED','Chegada do cursor não confirmada. Não ativei o botão.')
    controller=getattr(bridge,'_desktop_own_cursor',None)
    if controller:controller._invoke(lambda _:controller.stop_idle())
    sent=False
    try:
        if not current():return changed
        actual,node=_button_at(auto,d,point)
        if actual!=expected:return changed
        baseline=_baseline(auto,node,expected)
        pattern=node.GetInvokePattern()
        if not pattern or not getattr(pattern,'pattern',None):return changed
        if not current() or _button_at(auto,d,point)[0]!=expected or time.monotonic()>=expires:return changed
        budget.check_active()
        require_action_allowed('UIA_BUTTON_INVOKE')
        event=_episode(state,'brainnet','invoke',expected,cursor.get('trajectory',()),None,
                       _local_scene(prior[2],d,point) if prior else None,None,functions=baseline[0])
        event['prediction']=_prediction(state,expected,'invoke',event['before'])
        sent=True
        ok=pattern.Invoke(waitTime=0)
        event['invoke_ack']=bool(ok)
        effect=None
        if ok and (baseline[1]==0 or baseline[2]):
            for _ in range(10):
                if not current():break
                effect=_observed_effect(auto,d,point,expected,baseline)
                if effect:break
                time.sleep(.06)
        after=sample()
        if prior and after and prior[0]==after[0] and after[1]>event['at']:
            event['after']=_local_scene(after[2],d,point)
        if current() and _window_at(d,point)==expected[0]:
            event['effect']=effect
            _attribute(state,event,'invoke',event['at'],time.monotonic(),
                       ok and not effect and _unchanged(auto,d,point,expected,baseline))
            if event.get('confounded'):
                return reply('INVOKE_SENT','A mesma mudança ocorreu sem clique. Causa incerta. Não repeti.',
                             dispatched=True,goal_verified=False)
        if effect and event.get('outcome')==effect and current() and _window_at(d,point)==expected[0]:
            if prior and after and prior[0]==after[0]:_learn_effect(bridge,scope,event,crop)
            label='O controle do menu foi expandido.' if effect=='menu_expanded' else 'Um campo de pesquisa recebeu foco.'
            return reply('EFFECT_VERIFIED',label,dispatched=True,goal_verified=True,effect=effect)
        return reply('INVOKE_SENT' if ok else 'GOAL_UNVERIFIED',
                     'Ativação solicitada. Não confirmei o efeito específico. Não repeti.',
                     dispatched=True,goal_verified=False)
    except Exception:
        if sent:return reply('GOAL_UNVERIFIED','Resultado da ativação incerto. Não repeti.',dispatched=True,goal_verified=False)
        raise
    finally:
        if controller:
            try:controller._invoke(lambda _:controller.schedule_idle())
            except Exception:pass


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
    try:
        budget.check_active()
        require_action_allowed('OWN_CURSOR_DEMONSTRATION')
        state=_mouse_state(bridge,scope)
        pending=state.pop('pending',None)
        cmd=text.strip()
        if cmd.casefold() in ('/mouse histórico','/mouse historico'):
            if bridge._active_workspace_chat!=scope:return reply('TARGET_CHANGED','Conversa alterada.')
            lines=[]
            for e in state.get('interactions',[])[-8:]:
                who='Você' if e['actor']=='human' else 'BrainNet'
                action={'hover':'passagem','invoke':'ativação','press':'pressão','manual':'demonstração','replay':'reprodução'}[e['event']]
                effect={'menu_expanded':'menu expandido','search_focused':'pesquisa com foco'}.get(e['effect'])
                detail=effect or ('mudança visual sem efeito confirmado' if e.get('pixels_changed') else 'sem efeito confirmado')
                if e.get('confounded'):detail+=' · também ocorreu sem clique'
                if e.get('mispredicted'):detail+=' · previsão divergente, reavaliar alvo'
                if e.get('student'):detail+=' · aluno atualizado'
                if e.get('prediction'):detail+=' · previsão '+_forecast_text(e['prediction'])
                lines.append(f"{who} · {action} · {len(e['path'])} pontos · {detail}"+(' · H-MEM atualizada' if e.get('learned') else ''))
            return reply('OBSERVED','\n'.join(lines) or 'Sem interações nesta conversa.')
        if cmd.casefold() in ('/mouse persistir','/mouse temporário','/mouse temporario'):
            if bridge._active_workspace_chat!=scope:return reply('TARGET_CHANGED','Conversa alterada.')
            memory=bridge._get_kiwix_hmem()
            if memory is None:return reply('UNAVAILABLE','H-MEM indisponível.')
            enabled=cmd.casefold()=='/mouse persistir'
            memory.ui_persist(scope,enabled)
            return reply('UPDATED','Aluno local persistente nesta conversa. Guardo pesos e vetores revisados.'
                         if enabled else 'Cópia persistente removida. Aluno temporário nesta conversa.')
        if cmd.casefold()=='/mouse esquecer':
            learner=getattr(bridge,'_visual_mouse',None)
            if learner is not None:
                with learner.guard:learner.epoch+=1
            memory=getattr(bridge,'_get_kiwix_hmem',lambda:None)()
            if memory is not None:memory.forget_ui(scope)
            bridge._mouse_sessions.pop(scope,None)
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
        def visual_sample():
            learner=getattr(bridge,'_visual_mouse',None)
            sample=learner.source(time.monotonic()) if learner else None
            return sample if sample and sample[0][1]==scope and sample[0][-1]==d else None
        def scenes(prior,target,finished):
            after=visual_sample()
            if not prior or not after or prior[0]!=after[0]:return None,None
            deadline=finished+.15
            while after[1]<=finished and time.monotonic()<deadline:
                time.sleep(.025)
                after=visual_sample()
                if not after or prior[0]!=after[0]:return None,None
            l,t,r,b=target[4]
            pos=((l+r)//2,(t+b)//2)
            return _local_scene(prior[2],d,pos),_local_scene(after[2],d,pos) if after[1]>finished else None
        def propose(expected,point):
            window,_,aid,label,_=expected
            token=secrets.token_hex(5)
            state['pending']=(token,time.monotonic()+30,d,expected,point)
            identity=(label or aid)[:96]
            prior=visual_sample()
            scene=_local_scene(prior[2],d,point) if prior else None
            forecast=_forecast_text(_prediction(state,expected,'invoke',scene))
            return reply('AUTHORIZATION_REQUIRED',f'Botão “{identity}” em {window[3]}, monitor {d["number"]}, posição {point}. Previsão de efeito · {forecast}. Para ativar uma vez em até 30 segundos, use /mouse confirmar {token}')
        changed=reply('TARGET_CHANGED','Não confirmei o mesmo botão visível nessa janela e monitor. Nenhuma ativação enviada.')
        if not current():return changed
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            if confirm:
                return _invoke_verified(bridge,auto,d,point,expected,scope,state,current,expires,budget,reply,changed)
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
                prior=visual_sample()
                result=bridge._move_desktop_cursor('demonstration',demo)
                finished=time.monotonic()
                _episode(state,'brainnet','replay',found[0],(result.get('own_cursor') or {}).get('trajectory',()),None,*scenes(prior,found[0],finished),index=index)
                if result.get('status')=='EFFECT_VERIFIED' and (not current() or _button_at(auto,d,found[1])[0]!=found[0]):
                    return reply('GOAL_UNVERIFIED','Trajeto percorrido, mas o botão mudou. Nenhum clique enviado.')
                return result
            if request[1].lower()=='ensinar':
                prior=visual_sample()
                demo=_record_gesture(auto,d,check)
                finished=time.monotonic()
                if not demo or not current():
                    return reply('INCONCLUSIVE','Não confirmei deslocamento até um botão acessível em 8 segundos.')
                index=_remember_mouse(state,d,demo)
                _episode(state,'human','manual',demo[0],demo[2],demo[1],*scenes(prior,demo[0],finished),index=index)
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
        return reply('UNAVAILABLE',f'Operação interrompida ({type(exc).__name__}).')
    finally:lock.release()




def _episode(state,actor,event,button,path,key,before,after,*,index=None,effect=None,functions=()):
    """Ephemeral evidence, never an instruction or a permit."""
    import secrets
    row=dict(id=secrets.token_hex(8),actor=actor,event=event,window=button[0],target=button[1:],
             path=tuple(path),key=key,before=before,after=after,demo=index,effect=effect,
             functions=tuple(functions),at=time.monotonic())
    history=state.setdefault('interactions',[])
    history.append(row)
    del history[:-32]
    return row


def _local_scene(grid,d,point):
    if grid is None:return None
    x=(point[0]-d['left'])*32//d['width']
    y=(point[1]-d['top'])*18//d['height']
    return bytes(grid[j*32+i] for j in range(max(0,y-1),min(18,y+2))
                 for i in range(max(0,x-1),min(32,x+2)))


def _mouse_state(bridge,scope):
    states=bridge.__dict__.setdefault('_mouse_sessions',{})
    if scope not in states and len(states)>=8:states.pop(next(iter(states)))
    return states.setdefault(scope,{})


def _button_crop(manager,d,button,at):
    """Use only the image attached to the exact observation, never recapture."""
    import base64,io,math
    from PIL import Image
    preview=getattr(manager,'preview',None)
    if not preview or not manager.allow_capture:return None
    with preview.condition:
        sample=preview.motor_sample
        if sample and sample[1]==d and sample[2]==at and preview._active(sample[0]):
            raw=preview._images.get(preview.latest['seq']) if preview.latest else None
        else:raw=None
    if raw:
        with Image.open(io.BytesIO(base64.b64decode(raw))) as img:image=img.convert('L')
    else:
        saved=getattr(getattr(manager,'_continuous_vision',None),'motor_image',None)
        if not saved or saved[0]!=at:return None
        image=saved[1]
    l,t,r,b=button[4]
    x,y=d['left'],d['top']
    sx,sy=image.width/d['width'],image.height/d['height']
    rect=(int((l-x)*sx),int((t-y)*sy),math.ceil((r-x)*sx),math.ceil((b-y)*sy))
    if not (0<=rect[0]<rect[2]<=image.width and 0<=rect[1]<rect[3]<=image.height):return None
    return image.crop(rect)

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
        self.hover=None
        self.probed=False
        self.previous_grid=None
        self.next_hover_check=0.

    def configure(self,mode=None):
        with self.guard:
            if mode is not None:
                self.mode=mode
                worker=getattr(self.manager,'_continuous_vision',None)
                if worker is not None:
                    worker.motor_enabled=mode=='waves'
                    worker.motor_image=worker.motor_sample=None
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
        previous=self.previous_grid
        if not pressed:self.previous_grid=grid
        if self.pending:
            started,pos,demo,before,baseline,crop=self.pending
            if now-started>3 or (pressed and (self.armed or pressed!=[demo[1]])):
                self.reset()
                return
            if not pressed:self.armed=True
            if pressed or at<started+.08:return
            if d not in preview_displays():
                self.reset()
                return
            changed=_local_change(before,grid,d,pos)
            effect=_observed_effect(auto,d,pos,demo[0],baseline) if demo[1]==1 else None
            if (not effect and demo[1]==1 and baseline and (baseline[1]==0 or baseline[2])
                    and now-started<.6):return
            self.pending=None
            if not self.lock.acquire(False):return
            try:
                with self.guard:
                    live=self.source(time.monotonic())
                    if not live or live[0]!=context:return
                    if _window_at(d,pos)!=demo[0][0]:
                        self.reset()
                        return
                    state=_mouse_state(self.bridge,scope)
                    index=_remember_mouse(state,d,demo,changed)
                    if index is None:self.status='FULL'
                    event=_episode(state,'human','press',demo[0],demo[2],demo[1],
                        _local_scene(before,d,pos),_local_scene(grid,d,pos),index=index,effect=effect)
                    event['functions']=baseline[0] if baseline else ()
                    event['pixels_changed']=changed
                    _attribute(state,event,{1:'left',2:'right',4:'middle'}[demo[1]],started,at,
                               demo[1]==1 and not effect and _unchanged(auto,d,pos,demo[0],baseline))
                    _learn_effect(self.bridge,scope,event,crop)
            finally:self.lock.release()
            return
        if not pressed:self.armed=True
        if not self.armed:return
        # A transient menu can open and close before the pointer leaves.
        # Observe a bounded number of fresh frames even when the pointer is still.
        if self.hover and not pressed:
            target,prior,base,started,path,*_=self.hover
            left=not contains(target[4],point)
            probe=self.next_hover_check<=at<=started+1.5 and (base[1]==0 or base[2])
            if left or probe:
                self.next_hover_check=at+.12
                effect=_observed_effect(auto,d,path[-1],target,base)
                if left or effect:
                    self.hover=None
                    stable=not effect and at-started>=.6 and _unchanged(auto,d,path[-1],target,base)
                    if self.lock.acquire(False):
                        try:
                            live=self.source(now)
                            if live and live[0]==context and _window_at(d,path[-1])==target[0]:
                                state=_mouse_state(self.bridge,scope)
                                event=_episode(state,'human','hover',target,path,None,prior,
                                               _local_scene(grid,d,path[-1]),effect=effect)
                                _attribute(state,event,'hover',started,at,stable)
                        finally:self.lock.release()
            if self.hover and now-started>1.5 and self.hover[6] is not None:
                self.hover=(*self.hover[:6],None)
        if not self.points or self.points[-1]!=point:
            self.probed=False
            if now-self.last_move>1.2:self.points=[]
            self.points.append(point)
            self.points=self.points[-120:]
            self.last_move=now
        if not pressed:
            if not self.probed and now-self.last_move>=.12 and len(self.points)>=2:
                self.probed=True
                target,node=_button_at(auto,d,point)
                if target:
                    self.next_hover_check=now+.08
                    self.hover=(target,_local_scene(grid,d,point),_baseline(auto,node,target),now,tuple(self.points),
                                grid,_button_crop(self.manager,d,target,at))
            return
        self.armed=False
        points,self.points=self.points,[]
        hover,self.hover=self.hover,None
        if len(pressed)!=1 or len(points)<2 or now-self.last_move>1.2 or d not in preview_displays():return
        button,_=_button_at(auto,d,point)
        if not button:return
        baseline=hover[2] if hover and hover[0]==button and now-hover[3]<=1.5 else None
        # If already changed on button-down, the ordering cannot be established.
        if baseline and not _unchanged(auto,d,point,button,baseline):baseline=None
        crop=hover[6] if baseline else None
        before=hover[5] if baseline else previous or grid
        offsets=tuple((x-point[0],y-point[1]) for x,y in
                      (points[round(i*(len(points)-1)/31)] for i in range(32)))
        self.pending=(now,point,(button,pressed[0],offsets),before,baseline,crop)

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
