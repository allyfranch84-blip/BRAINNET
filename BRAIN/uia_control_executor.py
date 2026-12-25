"""Revalidated UI Automation actions; no COM objects cross threads."""
import ctypes
from ctypes import wintypes
import psutil
from execution_authority import current_authorization, require_action_allowed


def last_input_snapshot():
    class LASTINPUTINFO(ctypes.Structure):
        _fields_=[('cbSize',wintypes.UINT),('dwTime',wintypes.DWORD)]
    info=LASTINPUTINFO();info.cbSize=ctypes.sizeof(info)
    try:
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):return None
        now=ctypes.windll.kernel32.GetTickCount() & 0xffffffff
        return {'tick':int(info.dwTime),'idle_ms':(now-int(info.dwTime))&0xffffffff}
    except (OSError,AttributeError):return None


def reanchor_ui_input(expected_scene,allowed_focuses,*,observe,foreground,snapshot,check_active,deadline,
                      clock=None,sleep=None,wait_seconds=4.):
    """Read-only execution boundary: fresh idle receipt plus unchanged UI.
    A pre-planning keyboard release or pointer movement is not itself a veto.
    Never use this to certify a change after a dispatched operation.
    """
    import time
    clock=clock or time.monotonic;sleep=sleep or time.sleep
    end=min(deadline,clock()+wait_seconds)
    allowed=set(allowed_focuses)-{None,0}
    if not allowed:return {'code':'FOCUS_UNKNOWN'}
    last_code='USER_INPUT_BUSY'
    while clock()<end:
        check_active()
        before_focus=foreground()
        if before_focus and before_focus not in allowed:return {'code':'FOCUS_CHANGED'}
        first=snapshot()
        if not first or type(first.get('tick')) is not int or type(first.get('idle_ms')) is not int:
            last_code='UI_INPUT_UNKNOWN'
        elif before_focus in allowed and first['idle_ms']>=750:
            scene=observe()
            check_active()
            second=snapshot()
            after_focus=foreground()
            if after_focus and after_focus not in allowed:return {'code':'FOCUS_CHANGED'}
            if after_focus==before_focus and second and second.get('tick')==first['tick'] and second.get('idle_ms',0)>=750:
                if scene is None or scene!=expected_scene:return {'code':'UI_SCENE_CHANGED'}
                return {'code':'UI_INPUT_REANCHORED','baseline':second,'focus':after_focus}
            last_code='USER_INPUT_BUSY'
        else:
            last_code='FOCUS_UNKNOWN' if not before_focus else 'USER_INPUT_BUSY'
        sleep(min(.10,max(0.,end-clock())))
    return {'code':last_code}


def activate_ui_control(descriptor, action, *, value=None, baseline_input=None):
    """Called inside the actuator lock, in one dedicated COM-initialized thread."""
    require_action_allowed('ACTIVATE_UI_CONTROL')
    token=current_authorization()
    if token is None or token.is_set():return {'status':'ACTION_BLOCKED','reason':'authorization unavailable or revoked'}
    if action not in ('CLICK','EXPAND','SELECT','TOGGLE','SET_VALUE','INVOKE'):
        return {'status':'ACTION_BLOCKED','reason':'unsupported intent'}
    if not isinstance(descriptor,dict) or not descriptor.get('name') or not descriptor.get('runtime_id'):
        return {'status':'ACTION_BLOCKED','reason':'target identity incomplete'}
    sent=False
    try:
        hwnd=int(descriptor['hwnd']);pid=int(descriptor['pid']);birth=float(descriptor['process_started'])
        if ctypes.windll.user32.GetForegroundWindow()!=hwnd or not ctypes.windll.user32.IsWindow(hwnd):
            return {'status':'ACTION_BLOCKED','reason':'window not foreground or expired'}
        current_pid=wintypes.DWORD();ctypes.windll.user32.GetWindowThreadProcessId(hwnd,ctypes.byref(current_pid))
        if current_pid.value!=pid or psutil.Process(pid).create_time()!=birth:
            return {'status':'ACTION_BLOCKED','reason':'process identity changed'}
        control_pid=pid
        if action=='INVOKE':
            # A UWP child remains anchored to the independently bound frame.
            control_pid=int(descriptor.get('control_pid',pid))
            if control_pid!=pid:
                import win32gui,win32process
                owner=psutil.Process(pid)
                if owner.name().casefold()!='applicationframehost.exe':return {'status':'ACTION_BLOCKED','reason':'foreign control owner'}
                children=[]
                def child(ch,_):
                    children.append(win32process.GetWindowThreadProcessId(ch)[1]);return True
                win32gui.EnumChildWindows(hwnd,child,None)
                if control_pid not in children or psutil.Process(control_pid).create_time()!=descriptor.get('control_started'):
                    return {'status':'ACTION_BLOCKED','reason':'hosted app identity changed'}
        current=last_input_snapshot()
        if (not isinstance(baseline_input,dict) or not isinstance(current,dict) or
            current.get('tick')!=baseline_input.get('tick') or current.get('idle_ms',0)<750):
            return {'status':'ACTION_BLOCKED','reason':'recent or unknown user activity'}
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            root=auto.ControlFromHandle(hwnd)
            if not root.Exists(0,0):return {'status':'ACTION_BLOCKED','reason':'window UIA unavailable'}
            matches=[]
            for index,(control,depth) in enumerate(auto.WalkTree(root,getChildren=lambda c:c.GetChildren())):
                if action=='INVOKE' and index>=1200:return {'status':'ACTION_BLOCKED','reason':'control traversal limit'}
                if depth>(24 if action=='INVOKE' else 6):continue
                try:
                    if str(control.Name).casefold()!=str(descriptor['name']).casefold():continue
                    if int(control.ProcessId)!=control_pid:continue
                    if action=='INVOKE' and tuple(control.GetRuntimeId())!=tuple(descriptor['runtime_id']):continue
                    matches.append(control)
                except Exception:continue
            if len(matches)!=1:return {'status':'ACTION_BLOCKED','reason':'target stale or ambiguous'}
            control=matches[0]
            if (tuple(control.GetRuntimeId())!=tuple(descriptor['runtime_id']) or
                (descriptor.get('automation_id') and control.AutomationId!=descriptor['automation_id']) or
                (descriptor.get('control_type') and control.ControlTypeName!=descriptor['control_type'])):
                return {'status':'ACTION_BLOCKED','reason':'target identity changed'}
            if action=='INVOKE' and (control.ControlTypeName!='ButtonControl' or control.IsPassword is not False):
                return {'status':'ACTION_BLOCKED','reason':'not a public native button'}
            if control.IsEnabled is not True or control.IsOffscreen is not False:
                return {'status':'ACTION_BLOCKED','reason':'target disabled, offscreen or unknown'}
            if action=='INVOKE':
                rect=control.BoundingRectangle
                if (int(rect.left),int(rect.top),int(rect.right),int(rect.bottom))!=tuple(descriptor.get('rect',())):
                    return {'status':'ACTION_BLOCKED','reason':'control geometry changed'}
            # Recheck after UIA traversal, inside the same serialised operation.
            require_action_allowed('ACTIVATE_UI_CONTROL')
            latest=last_input_snapshot()
            if token.is_set() or ctypes.windll.user32.GetForegroundWindow()!=hwnd or not latest or latest.get('tick')!=baseline_input.get('tick'):
                return {'status':'ACTION_BLOCKED','reason':'authority, focus or user input changed'}
            def get_pattern(name):
                try:
                    p=getattr(control,name)()
                    return p if p is not None and getattr(p,'pattern',None) is not None else None
                except Exception:return None
            pattern=None;method=None;before=None
            if action=='INVOKE':pattern=get_pattern('GetInvokePattern');method='INVOKE'
            elif action in ('CLICK','EXPAND'):
                pattern=get_pattern('GetExpandCollapsePattern')
                if pattern is not None:
                    before=pattern.ExpandCollapseState;method='EXPAND'
                elif action=='CLICK':pattern=get_pattern('GetInvokePattern');method='INVOKE'
            elif action=='SELECT':pattern=get_pattern('GetSelectionItemPattern');method='SELECT';before=pattern.IsSelected if pattern else None
            elif action=='TOGGLE':pattern=get_pattern('GetTogglePattern');method='TOGGLE';before=pattern.ToggleState if pattern else None
            elif action=='SET_VALUE':
                if not isinstance(value,str):return {'status':'ACTION_BLOCKED','reason':'string value required'}
                pattern=get_pattern('GetValuePattern');method='SET_VALUE';before=pattern.Value if pattern else None
            if pattern is None:return {'status':'ACTION_BLOCKED','reason':'compatible UIA pattern unavailable; visual fallback requires approval'}
            require_action_allowed('ACTIVATE_UI_CONTROL')
            sent=True
            if method=='EXPAND':ok=pattern.Expand(waitTime=0)
            elif method=='INVOKE':ok=pattern.Invoke(waitTime=0)
            elif method=='SELECT':ok=pattern.Select(waitTime=0)
            elif method=='TOGGLE':ok=pattern.Toggle(waitTime=0)
            else:ok=pattern.SetValue(value,waitTime=0)
            if ok is not True and action!='INVOKE':return {'status':'ACTION_FAILED','reason':'UIA operation failed','method':method}
            effect=False
            try:
                if method=='EXPAND':effect=before != pattern.ExpandCollapseState and pattern.ExpandCollapseState==1
                elif method=='SELECT':effect=pattern.IsSelected is True
                elif method=='TOGGLE':effect=before != pattern.ToggleState
                elif method=='SET_VALUE':effect=pattern.Value==value
            except Exception:pass
            return {'status':'EFFECT_VERIFIED' if effect else 'GOAL_UNVERIFIED',
                    'action_state':'ACTION_EXECUTED','effect_verified':effect,'goal_verified':False,
                    'method':method,'reason':'UIA effect observed' if effect else 'effect not independently verified'}
    except Exception as exc:
        return {'status':'ACTION_FAILED' if sent else 'ACTION_BLOCKED','reason':f'UIA operation failed: {type(exc).__name__}'}
