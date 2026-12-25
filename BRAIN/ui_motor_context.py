"""Live UIA grounding for a user-selected window. No stored coordinates or COM objects."""
import math
import os
import subprocess
import time
import uuid
import unicodedata

CONTROL_TYPES = frozenset(('ButtonControl','SplitButtonControl','MenuItemControl','TabItemControl',
    'CheckBoxControl','RadioButtonControl','ComboBoxControl','EditControl','ListItemControl',
    'TreeItemControl','HyperlinkControl','SliderControl','ScrollBarControl','DataItemControl',
    'MenuBarControl','ToolBarControl'))
_COMMAND_HOSTS = frozenset({
    'cmd.exe', 'powershell.exe', 'pwsh.exe', 'wscript.exe', 'cscript.exe',
    'mshta.exe', 'rundll32.exe', 'regsvr32.exe', 'msiexec.exe',
})


def normalize(value):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', str(value).casefold())
                           if not unicodedata.combining(c)).split())


def _shortcut_target(path):
    """Resolve a Windows shortcut without executing it."""
    import win32com.client
    shortcut = win32com.client.Dispatch('WScript.Shell').CreateShortcut(path)
    return shortcut.Targetpath, shortcut.Arguments


def dynamic_launch_path(entry):
    """Return one verified executable from an enumerated inventory entry.

    A ``.lnk`` is never dispatched directly: its resolved target must be an
    existing executable and it must carry no arguments.  This keeps an LLM
    supplied application name from becoming a shell command or an implicit
    command chain stored inside a shortcut.
    """
    if not isinstance(entry, dict) or entry.get('tipo') not in ('PATH', 'LNK'):
        return None, 'APP_NOT_ENUMERATED'
    path = entry.get('cmd')
    if not isinstance(path, str) or not path:
        return None, 'APP_ENTRY_INVALID'
    if entry['tipo'] == 'LNK':
        if not os.path.isfile(path):
            return None, 'APP_ENTRY_INVALID'
        try:
            path, arguments = _shortcut_target(path)
        except Exception:
            return None, 'APP_SHORTCUT_UNRESOLVED'
        if not isinstance(arguments, str) or arguments.strip():
            return None, 'APP_SHORTCUT_ARGUMENTS_BLOCKED'
    if (not isinstance(path, str) or not os.path.isabs(path)
            or not os.path.isfile(path) or os.path.splitext(path)[1].casefold() != '.exe'):
        return None, 'APP_ENTRY_INVALID'
    if os.path.basename(path).casefold() in _COMMAND_HOSTS:
        return None, 'APP_COMMAND_HOST_BLOCKED'
    return path, None


def find_window(query, *, allow_minimized=False):
    import win32gui, win32process
    import psutil
    from uia_chat_readonly import inspect_window
    from intent_grounding import canonical_app
    key = normalize(query)
    canonical=canonical_app(query)
    if not key:
        return {'status':'TARGET_REQUIRED'}
    matches = []
    def visit(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd) or (not allow_minimized and win32gui.IsIconic(hwnd)):
                return True
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == os.getpid():
                return True
            title = win32gui.GetWindowText(hwnd)
            process = psutil.Process(pid).name()
            # For a known application, a browser title mentioning it is not that application.
            if not title or (canonical_app(process)!=canonical if canonical else not (key in normalize(title) or key in normalize(process))):
                return True
            identity = inspect_window(hwnd)
            if identity and identity['pid'] == pid:
                matches.append({**identity,'app':process})
        except Exception:
            pass
        return True
    win32gui.EnumWindows(visit, None)
    if len(matches) != 1:
        return {'status':'TARGET_AMBIGUOUS' if matches else 'TARGET_NOT_FOUND','count':len(matches)}
    return {'status':'BOUND','window':matches[0]}


def same_window(window, *, foreground=False, allow_minimized=False):
    import win32gui
    from uia_chat_readonly import inspect_window
    try:
        current = inspect_window(window['hwnd'])
        return bool(current and current['pid']==window['pid'] and current['started']==window['started']
                    and (allow_minimized or not win32gui.IsIconic(window['hwnd']))
                    and (not foreground or win32gui.GetForegroundWindow()==window['hwnd']))
    except Exception:
        return False


def eligible_controls(rows, pid):
    result = []
    for row in rows:
        name = row.get('name')
        rect = row.get('rect')
        runtime = row.get('runtime_id')
        if (row.get('process_id') != pid or (row.get('control_type') not in CONTROL_TYPES
                and row.get('invoke_supported') is not True and row.get('expand_collapse_supported') is not True)
            or not isinstance(name,str) or not name.strip() or len(name)>160
            or row.get('is_enabled') is not True or row.get('is_offscreen') is not False
            or not isinstance(runtime,(list,tuple)) or not runtime
            or not isinstance(rect,(list,tuple)) or len(rect)!=4
            or any(type(v) is not int for v in rect) or rect[0]>=rect[2] or rect[1]>=rect[3]):
            continue
        result.append({'name':name,'type':row['control_type'],'runtime_id':tuple(runtime),
                       'rect':tuple(rect),'automation_id':row.get('automation_id')})
    return result


def stable_foreground(*, deadline):
    """Zero is an incomplete observation during a Windows focus transition."""
    import win32gui
    hwnd=win32gui.GetForegroundWindow()
    end=min(deadline,time.monotonic()+.8)
    while not hwnd and time.monotonic()<end:
        time.sleep(.025)
        hwnd=win32gui.GetForegroundWindow()
    return int(hwnd or 0)


def activate_selected_window(window, expected_foreground, *, deadline, previous_window=None):
    """Transfer focus only from our own chat to the explicitly selected window."""
    from execution_authority import require_action_allowed
    import win32gui, win32process
    def result(code, current):
        return {'status':'READY' if code=='FOCUS_READY' else 'ACTION_BLOCKED',
                'code':code,'expected_focus':expected_foreground,
                'observed_focus':current,'target_hwnd':window['hwnd']}
    require_action_allowed('UI_TARGET')
    current=stable_foreground(deadline=deadline)
    if not same_window(window,allow_minimized=True):
        return result('CONTEXT_UNAVAILABLE',current)
    if current==window['hwnd'] and same_window(window,foreground=True):
        return result('FOCUS_READY',current)
    if not current:
        return result('FOCUS_TRANSITION_TIMEOUT',0)
    if expected_foreground and current!=expected_foreground:
        return result('FOCUS_CHANGED',current)
    try:
        _,pid=win32process.GetWindowThreadProcessId(current)
        previous_verified=(previous_window is not None and current==previous_window['hwnd'] and same_window(previous_window,foreground=True))
        if pid!=os.getpid() and not previous_verified and current!=window['hwnd']:
            return result('FOCUS_NOT_OWNED',current)
        require_action_allowed('UI_TARGET')
        if time.monotonic()>=deadline:
            return result('FOCUS_EXPIRED',current)
        try:
            if win32gui.GetWindowPlacement(window['hwnd'])[1] in (2,6,7):
                win32gui.ShowWindow(window['hwnd'],9)
            require_action_allowed('UI_TARGET')
            win32gui.SetForegroundWindow(window['hwnd'])
        except Exception:
            # The API can report failure even while the activation is in flight.
            pass
    except Exception:
        return result('FOCUS_UNAVAILABLE',win32gui.GetForegroundWindow())
    end=min(deadline,time.monotonic()+1.2)
    while time.monotonic()<end:
        require_action_allowed('UI_TARGET')
        observed=win32gui.GetForegroundWindow()
        if observed==window['hwnd'] and same_window(window,foreground=True):
            return result('FOCUS_READY',observed)
        if observed and observed!=current:
            return result('FOCUS_CHANGED',observed)
        time.sleep(.04)
    return result('FOCUS_UNAVAILABLE',win32gui.GetForegroundWindow())


def observe_active(window, eye, *, expected_foreground, deadline):
    focus=activate_selected_window(window,expected_foreground,deadline=deadline)
    if focus['status']!='READY':
        # A read-only inspection can still describe an inactive window.
        scene=observe(window,eye,foreground=False)
        return {**scene,'foreground_verified':False,'focus_code':focus['code']}
    return {**observe(window,eye,foreground=True),'foreground_verified':True}


def observe(window, eye, *, foreground=False):
    if not same_window(window,foreground=foreground):
        return {'status':'CONTEXT_CHANGED','controls':[]}
    try:
        rows = eye.scan_uia_properties(window['hwnd'],max_controls=1200,max_depth=24)
        if not same_window(window,foreground=foreground):
            return {'status':'CONTEXT_CHANGED','controls':[]}
        controls = eligible_controls(rows,window['pid'])
        # A bounded scan cannot establish uniqueness if it reached its limit.
        if len(rows)>=1200:
            return {'status':'SCAN_LIMIT','controls':[]}
        from collections import Counter
        eligible_ids={c['runtime_id'] for c in controls}
        rejected=[]
        reasons=Counter()
        for row in rows:
            runtime=row.get('runtime_id')
            if isinstance(runtime,(tuple,list)) and tuple(runtime) in eligible_ids:
                continue
            if row.get('process_id')!=window['pid']:
                reasons['outro processo']+=1
                continue
            name=row.get('name')
            if not isinstance(name,str) or not name.strip():
                reasons['sem nome']+=1
                continue
            if row.get('is_offscreen') is True:
                reason='fora da vista'
            elif row.get('is_enabled') is not True:
                reason='desabilitado/estado desconhecido'
            elif row.get('control_type') not in CONTROL_TYPES and row.get('invoke_supported') is not True and row.get('expand_collapse_supported') is not True:
                reason='tipo sem interação reconhecida'
            else:
                reason='identidade/geometria/visibilidade incompleta'
            reasons[reason]+=1
            # Only control labels, never read edit/document values.
            if row.get('control_type') not in ('EditControl','DocumentControl','TextControl') and len(name)<=160:
                rejected.append({'name':name,'type':row.get('control_type'),'reason':reason})
        return {'status':'OBSERVED' if controls else 'NO_VISIBLE_CONTROLS','controls':controls,'raw_count':len(rows),
                'rejection_counts':dict(reasons),'rejected':rejected[:150]}
    except Exception:
        return {'status':'UIA_UNAVAILABLE','controls':[]}


def resolve_target(controls, name):
    key = normalize(name)
    matches = [c for c in controls if normalize(c['name']) == key]
    if not matches:
        matches = [c for c in controls if c.get('automation_id') and normalize(c['automation_id']) == key]
    if len(matches)!=1:
        return {'status':'TARGET_AMBIGUOUS' if matches else 'TARGET_NOT_FOUND','count':len(matches)}
    return {'status':'RESOLVED','control':matches[0]}


def center(rect):
    return ((rect[0]+rect[2]-1)//2,(rect[1]+rect[3]-1)//2)


def waypoints(start,target,limit=150):
    distance=math.dist(start,target)
    count=math.ceil(distance/(limit-2))
    if count>32:
        raise ValueError('TARGET_TOO_FAR')
    return list(dict.fromkeys((round(start[0]+(target[0]-start[0])*i/count),
                               round(start[1]+(target[1]-start[1])*i/count))
                              for i in range(1,count+1))) if count else []


def hit_target(point, window, descriptor):
    """UIA point coordinates are physical screen coordinates; verify the actual hit or its ancestor."""
    if descriptor.get('source')=='OCR':
        from ui_ocr_grounding import revalidate
        return revalidate(point,window,descriptor)
    import uiautomation as auto
    if not same_window(window,foreground=True):
        return False
    try:
        with auto.UIAutomationInitializerInThread():
            control=auto.ControlFromPoint(*point)
            for _ in range(12):
                if control is None:
                    break
                if (int(control.ProcessId)==window['pid'] and tuple(control.GetRuntimeId())==descriptor['runtime_id']):
                    r=control.BoundingRectangle
                    return (control.IsEnabled is True and control.IsOffscreen is False
                            and (int(r.left),int(r.top),int(r.right),int(r.bottom))==descriptor['rect'])
                control=control.GetParentControl()
    except Exception:
        pass
    return False


def execute_target(window, step, eye, effector, *, task_id, deadline, expected_cursor, expected_foreground):
    """One serialized motor operation; select/reobserve/hit-test target before using existing motor."""
    from execution_authority import require_action_allowed, PhysicalMoveProposal, PhysicalMoveApproval, approved_physical_move_scope
    from capability_lab import observe_physical_monitor, observe_cursor_monitors
    from motor_intent import validate_plan
    import win32gui, win32process
    from effector import user32

    evidence=[]
    def result(code,status='ACTION_BLOCKED',**extra):
        return {'status':status,'code':code,'dispatched':bool(evidence),'waypoints':list(evidence),**extra}
    def active():
        require_action_allowed('UI_TARGET')
        if time.monotonic()>=deadline:
            raise TimeoutError('UI_TARGET_EXPIRED')
    def unchanged(obs,expected):
        return (obs.get('status')=='OBSERVED' and obs.get('coordinate_space')=='PHYSICAL'
                and all(obs.get(k)==expected.get(k) for k in ('cursor','monitor','monitor_rect')))
    def held():
        return any(user32.GetAsyncKeyState(vk)&0x8000 for vk in (1,2,4,5,6))

    validate_plan({'status':'execute','steps':[step]})
    if step['action'] not in ('move_to','click_target'):
        return result('INVALID_TARGET_ACTION')
    active()
    if not same_window(window,allow_minimized=True) or observe_cursor_monitors().get('interactive_desktop_verified') is not True:
        return result('CONTEXT_UNAVAILABLE')
    before=observe_physical_monitor()
    if not unchanged(before,expected_cursor) or held():
        return result('USER_INPUT_CHANGED')
    focus=activate_selected_window(window,expected_foreground,deadline=deadline)
    if focus['status']!='READY':
        return result(focus['code'],expected_focus=focus.get('expected_focus'),
                      observed_focus=focus.get('observed_focus'),target_hwnd=window['hwnd'])
    # Focus first, then anchor the motor to the current physical cursor.
    # A changed cursor during the focus handoff is not silently accepted.
    if not unchanged(observe_physical_monitor(),before) or held():
        return result('USER_INPUT_CHANGED')
    scene=observe(window,eye,foreground=True)
    match=resolve_target(scene.get('controls',[]),step['target'])
    if scene['status'] not in ('OBSERVED','NO_VISIBLE_CONTROLS','UIA_UNAVAILABLE'):
        return result(scene['status'])
    if match['status']=='TARGET_NOT_FOUND':
        from ui_ocr_grounding import find_text
        active()
        visual=find_text(window,step['target'])
        active()
        if visual['status']=='RESOLVED':
            if step['action']=='click_target':
                return result('OCR_AFFORDANCE_UNVERIFIED',status='OBSERVED',name=visual['control']['name'],
                              target=center(visual['control']['rect']),source='OCR')
            match=visual
        else:
            return result('TARGET_NOT_FOUND',control_count=len(scene.get('controls',[])),raw_count=scene.get('raw_count'),
                          rejected_matches=[c for c in scene.get('rejected',[]) if normalize(step['target']) in normalize(c['name'])][:8],
                          similar_names=[c['name'] for c in scene.get('controls',[]) if normalize(step['target']) in normalize(c['name'])][:8],
                          ocr_status=visual['status'],ocr_error=visual.get('error'),ocr_similar=visual.get('similar',[]))
    if match['status']!='RESOLVED':
        return result(match['status'],control_count=len(scene.get('controls',[])),raw_count=scene.get('raw_count'))
    descriptor=match['control']
    target=center(descriptor['rect'])
    rect=tuple(before['monitor_rect'])
    topology=before.get('display_topology',())
    from display_motor_geometry import route, monitor_at
    cross=not (rect[0]<=target[0]<rect[2] and rect[1]<=target[1]<rect[3])
    if cross and not topology:
        return result('TARGET_OTHER_MONITOR',target=target)
    if not hit_target(target,window,descriptor):
        return result('TARGET_OCCLUDED_OR_STALE')
    if not unchanged(observe_physical_monitor(),before):
        return result('USER_INPUT_CHANGED')
    start=tuple(before['cursor'])
    try:
        points=route(start,target,topology) if cross else waypoints(start,target)
    except ValueError as exc:
        return result('NO_CONNECTED_DISPLAY_PATH' if cross else 'TARGET_TOO_FAR',target=target)
    for point in points:
        active()
        current=observe_physical_monitor()
        expected_monitor=monitor_at(start,topology) if cross else (before['monitor'],rect)
        if expected_monitor is None:
            return result('DISPLAY_PATH_INVALID','PARTIAL' if evidence else 'ACTION_BLOCKED')
        expected={**before,'cursor':start,'monitor':expected_monitor[0],'monitor_rect':expected_monitor[1]}
        if (not same_window(window,foreground=True)
                or not unchanged(current,expected) or held()
                or (cross and current.get('display_topology')!=topology)):
            return result('CONTEXT_CHANGED','PARTIAL' if evidence else 'ACTION_BLOCKED')
        proposal=PhysicalMoveProposal(task_id,uuid.uuid4().hex,start,point,expected_monitor[0],expected_monitor[1],0,deadline,
                                      max_distance=150,duration_ms=300,display_topology=topology if cross else ())
        approval=PhysicalMoveApproval(proposal)
        if not approval.approve_explicitly(proposal.proposal_id) or not approval.consume(proposal,current):
            return result('SEGMENT_REJECTED','PARTIAL' if evidence else 'ACTION_BLOCKED')
        try:
            with approved_physical_move_scope(proposal):
                ok=effector.mouse_move(*point,profile='physical_diagnostic',tolerance=0)
        except Exception:
            return result('MOVE_INTERRUPTED','EFFECT_UNVERIFIED',dispatched=True)
        actual=observe_physical_monitor()
        arrived=monitor_at(point,topology) if cross else (before['monitor'],rect)
        if (ok is not True or arrived is None
                or not unchanged(actual,{**before,'cursor':point,'monitor':arrived[0],'monitor_rect':arrived[1]})
                or (cross and actual.get('display_topology')!=topology)):
            return result('MOVE_NOT_CONFIRMED','EFFECT_UNVERIFIED',after=actual.get('cursor'),dispatched=True)
        evidence.append(point)
        start=point
    active()
    arrived=monitor_at(target,topology) if cross else (before['monitor'],rect)
    final=observe_physical_monitor()
    if (arrived is None or not hit_target(target,window,descriptor)
            or not unchanged(final,{**before,'cursor':target,'monitor':arrived[0],'monitor_rect':arrived[1]})
            or (cross and final.get('display_topology')!=topology) or held()):
        return result('TARGET_CHANGED','PARTIAL' if evidence else 'ACTION_BLOCKED')
    if step['action']=='move_to':
        return result('TARGET_HIT_VERIFIED','EFFECT_VERIFIED',target=target,name=descriptor['name'],
                      control_type=descriptor['type'],source=descriptor.get('source','UIA'),dispatched=bool(evidence))
    active()
    ok=effector.mouse_click(step['button'],step['count'])
    return result('INPUT_ACCEPTED' if ok is True else 'INPUT_NOT_CONFIRMED',
                  'INPUT_SENT' if ok is True else 'EFFECT_UNVERIFIED',
                  target=target,name=descriptor['name'],control_type=descriptor['type'],
                  sent_count=step['count'] if ok is True else None,dispatched=True)


def open_application(app, *, deadline):
    """Launch only an enumerated OS application, then verify the live window."""
    from execution_authority import require_action_allowed
    import win32api
    import win32gui
    mapping = {
        'paint': ('mspaint.exe', ('mspaint.exe',)),
        'notepad': ('notepad.exe', ('notepad.exe',)),
        'calculator': ('calc.exe', ('CalculatorApp.exe','Calculator.exe','calc.exe')),
    }
    if not isinstance(app,str) or not app.strip() or len(app)>120:
        return {'status':'ACTION_BLOCKED','code':'UNKNOWN_APP','dispatched':False}
    from intent_grounding import canonical_app
    # Reuse the existing verified aliases for core Windows applications, then
    # require an exact DynamicAppInventory entry for all other application names.
    app=canonical_app(app) or normalize(app)
    static=mapping.get(app)
    def check():
        require_action_allowed('OPEN_APP')
        if time.monotonic() >= deadline:
            raise TimeoutError('OPEN_APP_EXPIRED')
    check()
    expected_image = None
    if static is None:
        from causal_trajectory import DynamicAppInventory
        entry = DynamicAppInventory().resolve_exact(app)
        path, code = dynamic_launch_path(entry)
        if code:
            return {'status':'ACTION_BLOCKED','code':code,'dispatched':False}
        expected_image = os.path.normcase(os.path.realpath(path))
    else:
        path = os.path.join(win32api.GetSystemDirectory(), static[0])

    def lookup():
        import win32process
        import psutil
        from uia_chat_readonly import inspect_window
        windows = []
        def visit(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
                    return True
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                process = psutil.Process(pid)
                name = process.name()
                if static is not None:
                    matches_process = name.casefold() in tuple(p.casefold() for p in static[1])
                else:
                    matches_process = os.path.normcase(os.path.realpath(process.exe())) == expected_image
                if matches_process:
                    identity = inspect_window(hwnd)
                    if identity and identity['pid'] == pid and identity['started'] == process.create_time():
                        windows.append({**identity, 'app': name})
            except Exception:
                pass
            return True
        win32gui.EnumWindows(visit, None)
        return windows
    matches=lookup()
    launched=False
    if not matches:
        if static is not None and not os.path.isfile(path):
            return {'status':'UNAVAILABLE','code':'APP_EXECUTABLE_MISSING','dispatched':False}
        check()
        subprocess.Popen([path],shell=False)
        launched=True
        while time.monotonic() < deadline:
            check()
            matches=lookup()
            if matches:
                break
            time.sleep(.15)
    if len(matches)!=1:
        return {'status':'GOAL_UNVERIFIED' if launched else 'ACTION_BLOCKED',
                'code':'APP_WINDOW_AMBIGUOUS' if matches else 'APP_WINDOW_UNCONFIRMED',
                'dispatched':launched}
    window=matches[0]
    check()
    # Do not steal focus from an unrelated application. A verified open window
    # is sufficient to bind context; physical actions revalidate focus separately.
    focused=win32gui.GetForegroundWindow()==window['hwnd']
    return {'status':'EFFECT_VERIFIED','code':'APP_WINDOW_VERIFIED','window':window,
            'focused':focused,'dispatched':launched}


# Search the actual Start menu catalogue; this is not a command line or
# a table of app-specific gestures. The catalogue is shared and read-only.
_START_APPS_CACHE=(0.,())
_START_SHELLS=frozenset(('startmenuexperiencehost.exe','searchhost.exe','searchapp.exe','shellexperiencehost.exe'))


_START_FOLDER_CACHE=(0.,())
_START_APP_QUERY='Get-StartApps -ErrorAction Stop | Select-Object Name,AppID | ConvertTo-Json -Compress'
_START_FOLDER_QUERY="$folder=(New-Object -ComObject Shell.Application).NameSpace('shell:AppsFolder'); if($null -eq $folder){exit 1}; @($folder.Items() | ForEach-Object { [PSCustomObject]@{Name=$_.Name;AppID=$_.Path} }) | ConvertTo-Json -Compress"


def _read_start_catalog(script):
    import json
    prefix='[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); '
    try:
        proc=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',prefix+script],
            capture_output=True,timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if proc.returncode or len(proc.stdout)>1024*1024:return ()
        rows=json.loads(proc.stdout.decode('utf-8-sig'))
        if isinstance(rows,dict):rows=[rows]
        if not isinstance(rows,list):return ()
        return tuple({'name':r['Name'],'id':r['AppID']} for r in rows if isinstance(r,dict)
                     and isinstance(r.get('Name'),str) and 0<len(r['Name'])<=160
                     and isinstance(r.get('AppID'),str) and 0<len(r['AppID'])<=512)
    except (OSError,ValueError,subprocess.SubprocessError):return ()


def apps_folder_catalog():
    global _START_FOLDER_CACHE
    now=time.monotonic()
    if now-_START_FOLDER_CACHE[0]<120 and _START_FOLDER_CACHE[1]:return _START_FOLDER_CACHE[1]
    out=_read_start_catalog(_START_FOLDER_QUERY)
    if out:_START_FOLDER_CACHE=(now,out)
    return out


def start_app_catalog():
    global _START_APPS_CACHE
    now=time.monotonic()
    if now-_START_APPS_CACHE[0]<120 and _START_APPS_CACHE[1]:return _START_APPS_CACHE[1]
    out=_read_start_catalog(_START_APP_QUERY) or apps_folder_catalog()
    if out:_START_APPS_CACHE=(now,out)
    return out


def _valid_app_label(target):
    return (isinstance(target,str) and 1<=len(target.strip())<=120
            and not any(ord(c)<32 or c in '<>|&;/\\:"' for c in target))


def _bind_start_app_status(target,rows):
    """Distinguish absence from ambiguity; never resolve an ambiguous exact name."""
    from intent_grounding import canonical_app
    if not _valid_app_label(target):return None,'INVALID_LABEL'
    key=normalize(target)
    canonical=canonical_app(target)
    exact={r['id'].casefold():r for r in rows if normalize(r['name'])==key}
    if len(exact)==1:return next(iter(exact.values())),'BOUND'
    if exact:return None,'AMBIGUOUS'
    if canonical:
        aliases={r['id'].casefold():r for r in rows if canonical_app(r['name'])==canonical}
        if len(aliases)==1:return next(iter(aliases.values())),'BOUND'
        if aliases:return None,'AMBIGUOUS'
    return None,'MISSING'


def bind_start_app(target,rows):
    """Resolve only an actual listed app, with no web or shell-command fallback."""
    return _bind_start_app_status(target,rows)[0]


def resolve_start_application(target,check_active):
    """Use the secondary inventory only on an actual miss, never on ambiguity."""
    check_active()
    rows=start_app_catalog()
    app,code=_bind_start_app_status(target,rows)
    receipt={'primary_count':len(rows),'secondary_count':None,'binding':code,
             'source':'START_CATALOG' if app else 'NONE'}
    if code=='MISSING':
        check_active()
        more=apps_folder_catalog()
        check_active()
        app,code=_bind_start_app_status(target,more)
        receipt.update(secondary_count=len(more),binding=code,source='APPS_FOLDER' if app else 'NONE')
    return app,receipt


def live_search_reference(target):
    """Permit search, not installation claims, from a validated app objective.

    An independent verification identity is required; selecting the exact
    uniquely observed local UIA app result is still mandatory before activation.
    """
    from intent_grounding import canonical_app
    if not _valid_app_label(target):return None
    canonical=canonical_app(target)
    if canonical:
        return {'name':target,'id':'live-search:'+canonical,'identity_kind':'LIVE_SEARCH_REFERENCE'}
    try:
        from causal_trajectory import DynamicAppInventory
        path,code=dynamic_launch_path(DynamicAppInventory().resolve_exact(target))
        if not code:
            return {'name':target,'id':'live-search:'+os.path.normcase(os.path.realpath(path)),
                    'identity_kind':'LIVE_SEARCH_REFERENCE'}
    except Exception:pass
    return None


_APP_CATEGORY=frozenset(('app','aplicativo','aplicacao','application','apps','aplicativos','aplicacoes','applications',
    'desktop app','aplicativo de area de trabalho','aplicativo da microsoft store','microsoft store app'))
_WEB_CATEGORY=frozenset(('web','site','website','pesquisar na web','search the web','resultado da web','web result','resultados da web'))
_SEARCH_ROW_TYPES=frozenset(('ButtonControl','ListItemControl','MenuItemControl','DataItemControl','CustomControl','GroupControl','PaneControl'))


def _search_parts(name):
    return [normalize(p) for line in str(name or '').splitlines() for p in line.split(',') if p.strip()]


def search_result_match(label,name,app_marker):
    """Require category evidence to distinguish the local app from web results."""
    from intent_grounding import canonical_app
    parts=_search_parts(name)
    if not parts or any(p in _WEB_CATEGORY for p in parts):return False
    category=app_marker or any(p in _APP_CATEGORY for p in parts[1:])
    native_name=normalize(label)
    candidate=parts[0]
    for marker in sorted(_APP_CATEGORY,key=len,reverse=True):
        if candidate.endswith(' '+marker):
            candidate=candidate[:-(len(marker)+1)];category=True;break
    if candidate!=native_name:
        a,b=canonical_app(candidate),canonical_app(native_name)
        if not a or a!=b:return False
    return bool(category)


def select_search_targets(label,rows):
    """Ground a local search result from its UIA hierarchy, not app-specific coordinates.

    Rows are shell-owned snapshots. Identical labels in unrelated web results
    never confer authority; a detail button needs a bounded matching app pane.
    """
    children={}
    for i,row in enumerate(rows):children.setdefault(row.get('parent'),[]).append(i)
    def subtree(i,depth):
        found=[i];front=[i]
        for _ in range(depth):
            front=[ch for p in front for ch in children.get(p,())]
            found+=front
        return found
    def parents(i,depth):
        result=[]
        for _ in range(depth):
            i=rows[i].get('parent')
            if i is None:break
            result.append(i)
        return result
    def visible(i):return bool(rows[i].get('eligible'))
    def label_at(i):return visible(i) and search_result_match(label,rows[i].get('name'),True)
    def category_at(i):return visible(i) and normalize(rows[i].get('name')) in _APP_CATEGORY
    def web_at(i):return visible(i) and any(p in _WEB_CATEGORY for p in _search_parts(rows[i].get('name')))
    def has_app(i,region):
        return (any(label_at(j) for j in region) and not any(web_at(j) for j in region)
                and (any(search_result_match(label,rows[j].get('name'),False) for j in region if visible(j))
                     or any(category_at(j) for j in region)
                     or any(category_at(j) for j in parents(i,3))))
    def other_row(i,region):
        return any(j!=i and visible(j) and rows[j].get('type') in ('ListItemControl','MenuItemControl','DataItemControl')
                   and rows[j].get('name') and not any(label_at(k) for k in subtree(j,2))
                   for j in region)
    row_candidates=[]
    for i,row in enumerate(rows):
        if not visible(i) or row.get('type') not in _SEARCH_ROW_TYPES:continue
        # Do not confuse a generic page/pane with a single actionable result.
        if row.get('type') in ('CustomControl','GroupControl','PaneControl') and not (row.get('focusable') or row.get('focused') or row.get('selected')):continue
        region=subtree(i,3)
        if len(region)>32 or other_row(i,region):continue
        if not (label_at(i) or any(label_at(j) for j in region[1:])):continue
        if has_app(i,region):row_candidates.append(i)
    # A nested button and its matching list item are one logical row; use the most specific control.
    row_candidates=[i for i in row_candidates if not any(i in parents(j,8) for j in row_candidates if j!=i)]
    if len(row_candidates)>1:return [],'LOCAL_APP_RESULT_AMBIGUOUS'
    detail=[]
    for i,row in enumerate(rows):
        if not visible(i) or row.get('type')!='ButtonControl' or normalize(row.get('name')) not in ('abrir','open'):continue
        for p in parents(i,4):
            if rows[p].get('parent') is None:break  # never bind a button to the entire search window
            region=subtree(p,4)
            if len(region)>32 or other_row(p,region):continue
            if has_app(p,region):
                detail.append(i);break
    if len(detail)==1:return [(detail[0],'OPEN_BUTTON')],'LOCAL_APP_OPEN_BUTTON'
    if len(detail)>1:return [],'LOCAL_APP_RESULT_AMBIGUOUS'
    if len(row_candidates)==1:return [(row_candidates[0],'APP_ROW')],'LOCAL_APP_ROW'
    if not any(label_at(i) for i in range(len(rows))):return [],'LOCAL_APP_LABEL_NOT_OBSERVED'
    return [],'LOCAL_APP_CATEGORY_OR_ACTION_UNCONFIRMED'


def execute_start_app_skill(app,adapter,check_active,on_step=None):
    """Reusable open-app primitive; each step emits a receipt before the next."""
    steps=[]
    dispatched=False
    def finish(status,code,window=None):
        out={'status':status,'code':code,'dispatched':dispatched,'goal_verified':status=='EFFECT_VERIFIED',
             'app_search_steps':steps,'operational_route':'START_APP_SEARCH',
             'reply':f"{app['name']}: "+('janela verificada.' if status=='EFFECT_VERIFIED' else code+'.')}
        if window:out['window']=window;out['context_window']=window
        if steps and steps[-1].get('search_observation'):
            obs=steps[-1]['search_observation'];out['reply']+=f" UIA: {obs['nodes']} controles; {obs['matches']} alvos; {obs['code']}."
        return out
    def record(step,result):
        nonlocal dispatched
        dispatched=dispatched or bool(result.get('dispatched'))
        steps.append({'step':step,'status':result.get('status','UNAVAILABLE'),'code':result.get('code','UNKNOWN'),
                      'verified':result.get('status')=='VERIFIED','dispatched':bool(result.get('dispatched'))})
        if isinstance(result.get('search_observation'),dict):steps[-1]['search_observation']=result['search_observation']
        if callable(on_step):on_step(app,len(steps),dict(steps[-1]))
    check_active()
    already=adapter.observe_app()
    if already:
        record('confirm_app',{'status':'VERIFIED','code':'APP_ALREADY_FOREGROUND'})
        return finish('EFFECT_VERIFIED','APP_ALREADY_FOREGROUND',already)
    for step in ('open_start','type_query','select_app'):
        check_active()
        result=getattr(adapter,step)()
        record(step,result)
        if result.get('status') not in ('VERIFIED','DISPATCHED'):return finish('GOAL_UNVERIFIED' if dispatched else 'TARGET_REQUIRED',result.get('code','UNCONFIRMED'))
    check_active()
    window=adapter.wait_app()
    record('confirm_app',{'status':'VERIFIED' if window else 'UNCONFIRMED','code':'APP_WINDOW_VERIFIED' if window else 'APP_WINDOW_UNCONFIRMED'})
    return finish('EFFECT_VERIFIED' if window else 'GOAL_UNVERIFIED','APP_WINDOW_VERIFIED' if window else 'APP_WINDOW_UNCONFIRMED',window)


class _StartAppAdapter:
    def __init__(self,app,eye,effector,budget):
        self.app=app;self.eye=eye;self.effector=effector;self.budget=budget
        self.expected_path=None
        from causal_trajectory import DynamicAppInventory
        try:
            entry=DynamicAppInventory().resolve_exact(app['name'])
            path,code=dynamic_launch_path(entry)
            if not code:self.expected_path=os.path.normcase(os.path.realpath(path))
        except Exception:pass

    def _check(self,action):
        from execution_authority import require_action_allowed
        self.budget.check_active();require_action_allowed(action)

    def _shell_focus(self):
        import win32gui,win32process,psutil
        try:
            hwnd=win32gui.GetForegroundWindow()
            if hwnd:
                pid=win32process.GetWindowThreadProcessId(hwnd)[1]
                if psutil.Process(pid).name().casefold() in _START_SHELLS:return hwnd
                return None
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                node=auto.GetFocusedControl()
                if node and node.HasKeyboardFocus and psutil.Process(node.ProcessId).name().casefold() in _START_SHELLS:
                    for _ in range(12):
                        if not node:break
                        h=node.NativeWindowHandle
                        if h:
                            root=win32gui.GetAncestor(h,2) or h
                            owner=win32process.GetWindowThreadProcessId(root)[1]
                            if psutil.Process(owner).name().casefold() in _START_SHELLS:return root
                        node=node.GetParentControl()
        except Exception:pass
        return None

    def observe_app(self):
        import win32gui,win32process,psutil
        from system_intent import app_process_names,hosted_app_window
        from uia_chat_readonly import inspect_window
        from intent_grounding import canonical_app
        try:
            hwnd=win32gui.GetForegroundWindow()
            if not hwnd or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):return None
            pid=win32process.GetWindowThreadProcessId(hwnd)[1]
            process=psutil.Process(pid)
            name=process.name().casefold()
            if name in _START_SHELLS:return None
            canonical=canonical_app(self.app['name'])
            same=bool(self.expected_path and os.path.normcase(os.path.realpath(process.exe()))==self.expected_path)
            if not same and canonical:
                same=(name in app_process_names(canonical) or canonical_app(name)==canonical
                      or (name=='applicationframehost.exe' and bool(hosted_app_window(canonical,hwnd))))
            if not same and self.app.get('identity_kind')!='LIVE_SEARCH_REFERENCE':
                # AppUserModelID is identity rather than a caption. A packaged
                # app may have a child process under ApplicationFrameHost.
                candidates=[pid]
                if name=='applicationframehost.exe':
                    def child(ch,_):
                        candidates.append(win32process.GetWindowThreadProcessId(ch)[1]);return True
                    win32gui.EnumChildWindows(hwnd,child,None)
                same=bool(self.app.get('id')) and any(_process_aumid(p).casefold()==self.app['id'].casefold() for p in set(candidates))
            if not same:return None
            identity=inspect_window(hwnd)
            if identity and identity['pid']==pid and identity['started']==process.create_time():
                return {**identity,'app':process.name()}
        except Exception:pass
        return None

    def open_start(self):
        from focus_isolation import suspend_master_shell_focus
        from visual_attention import TemporalScreenTransition,capture_transition_grid
        self._check('HOTKEY')
        suspend_master_shell_focus(15.)
        if self._shell_focus():
            return {'status':'VERIFIED','code':'SHELL_ALREADY_FOCUSED','dispatched':False}
        import ctypes
        visual=TemporalScreenTransition(capture_transition_grid)
        visual.begin()
        try:
            self._check('HOTKEY')
            raw=ctypes.windll.user32
            try:raw.keybd_event(0x5B,0,0,0)
            finally:raw.keybd_event(0x5B,0,2,0)
            end=min(self.budget.deadline_monotonic,time.monotonic()+2.0)
            while time.monotonic()<end:
                self.budget.check_active()
                visual.sample()
                if self._shell_focus():return {'status':'VERIFIED','code':'START_SEARCH_FOCUS','dispatched':True}
                time.sleep(.12)
            # No arbitrary typing on mere pixel movement. A single OS-level
            # search accelerator is a safe way to acquire search focus.
            self._check('HOTKEY')
            self.effector.send_hotkey(['win','s'])
            end=min(self.budget.deadline_monotonic,time.monotonic()+2.0)
            while time.monotonic()<end:
                self.budget.check_active()
                if self._shell_focus():return {'status':'VERIFIED','code':'SEARCH_FOCUS_RECOVERED','dispatched':True}
                time.sleep(.12)
            return {'status':'UNCONFIRMED','code':'SEARCH_FOCUS_UNCONFIRMED','dispatched':True}
        finally:visual.close()

    def type_query(self):
        from focus_isolation import suspend_master_shell_focus
        import uiautomation as auto
        import psutil
        self._check('TYPE')
        suspend_master_shell_focus(12.)
        if not self._shell_focus():return {'status':'UNCONFIRMED','code':'SEARCH_FOCUS_CHANGED'}
        with auto.UIAutomationInitializerInThread():
            node=auto.GetFocusedControl()
            if node and node.HasKeyboardFocus and node.ControlTypeName=='EditControl' and psutil.Process(node.ProcessId).name().casefold() in _START_SHELLS:
                self._check('HOTKEY')
                self.effector.send_hotkey(['ctrl','a'])
        sent=False
        for i in range(0,len(self.app['name']),8):
            self._check('TYPE')
            if not self._shell_focus():return {'status':'UNCONFIRMED','code':'SEARCH_FOCUS_CHANGED','dispatched':sent}
            sent=True
            if self.effector.send_text(self.app['name'][i:i+8]) is not True:
                return {'status':'UNCONFIRMED','code':'SEARCH_INPUT_UNCONFIRMED','dispatched':True}
        # Dispatch is not proof of search; the next read locates the app result.
        return {'status':'DISPATCHED','code':'QUERY_SENT_TO_SHELL','dispatched':sent}

    @staticmethod
    def _selected(node):
        try:
            pattern=node.GetSelectionItemPattern()
            if pattern and getattr(pattern,'pattern',None) and pattern.IsSelected:return True
        except Exception:pass
        try:
            legacy=node.GetLegacyIAccessiblePattern()
            return bool(legacy and getattr(legacy,'pattern',None) and int(legacy.State)&2)
        except Exception:return False

    def _query_has_focus(self,auto):
        import psutil
        try:
            node=auto.GetFocusedControl()
            if not node or not node.HasKeyboardFocus or node.ControlTypeName!='EditControl' or node.IsPassword:return False
            if psutil.Process(node.ProcessId).name().casefold() not in _START_SHELLS:return False
            value=node.GetValuePattern()
            return bool(value and normalize(value.Value)==normalize(self.app['name']))
        except Exception:return False

    def _result_nodes(self,auto):
        import psutil
        from collections import deque
        hwnd=self._shell_focus()
        if not hwnd:
            self._search_diagnostics={'code':'SEARCH_FOCUS_CHANGED','nodes':0,'matches':0}
            return []
        root=auto.ControlFromHandle(hwnd)
        rows=[];nodes=[];queue=deque([(root,None,0)])
        owners={}
        while queue:
            self.budget.check_active()
            node,parent,depth=queue.popleft()
            if len(rows)>=700 or depth>30:
                self._search_diagnostics={'code':'SEARCH_TREE_LIMIT','nodes':len(rows),'matches':0}
                return []
            try:
                pid=node.ProcessId
                if pid not in owners:owners[pid]=psutil.Process(pid).name().casefold() in _START_SHELLS
                if not owners[pid] and parent is not None:continue
                name=node.Name;kind=node.ControlTypeName
                rect=node.BoundingRectangle
                box=tuple(map(int,(rect.left,rect.top,rect.right,rect.bottom)))
                shown=not node.IsOffscreen and not node.IsPassword
                eligible=bool(owners[pid] and shown and node.IsEnabled and box[0]<box[2] and box[1]<box[3])
                row={'parent':parent,'name':name,'type':kind,'eligible':eligible,'pid':pid,'box':box,
                     'focused':False,'focusable':False,'selected':False}
                if eligible and kind in _SEARCH_ROW_TYPES:
                    row.update(focused=bool(node.HasKeyboardFocus),focusable=bool(node.IsKeyboardFocusable),selected=self._selected(node))
                index=len(rows);rows.append(row);nodes.append(node)
                # Keep the top-level root even when its geometry is empty.
                if shown or parent is None:
                    queue.extend((child,index,depth+1) for child in node.GetChildren())
            except Exception:
                self._search_diagnostics={'code':'SEARCH_TREE_READ_ERROR','nodes':len(rows),'matches':0}
                return []
        matches,code=select_search_targets(self.app['name'],rows)
        self._search_diagnostics={'code':code,'nodes':len(rows),'matches':len(matches)}
        candidates=[]
        for index,route in matches:
            node=nodes[index];row=rows[index]
            try:rid=tuple(node.GetRuntimeId())
            except Exception:continue
            if rid:candidates.append(((row['pid'],rid,row['box'],route),node))
        if matches and not candidates:self._search_diagnostics['code']='APP_RESULT_IDENTITY_MISSING'
        return candidates

    def select_app(self):
        import uiautomation as auto
        import win32gui,win32process,psutil
        end=min(self.budget.deadline_monotonic,time.monotonic()+7.0)
        self._search_diagnostics={'code':'LOCAL_APP_RESULT_NOT_UNIQUE','nodes':0,'matches':0}
        def finish(status,code,dispatched=False):
            return {'status':status,'code':code,'dispatched':dispatched,'search_observation':dict(self._search_diagnostics)}
        with auto.UIAutomationInitializerInThread():
            while time.monotonic()<end:
                self._check('READ')
                if not self._shell_focus():return finish('UNCONFIRMED','SEARCH_FOCUS_CHANGED')
                candidates=self._result_nodes(auto)
                if len(candidates)!=1:
                    time.sleep(.15);continue
                expected,node=candidates[0]
                fresh=self._result_nodes(auto)
                if len(fresh)!=1 or fresh[0][0]!=expected:continue
                node=fresh[0][1]
                pid,_,box,route=expected
                point=((box[0]+box[2])//2,(box[1]+box[3])//2)
                try:
                    hit=win32gui.WindowFromPoint(point)
                    if not hit or psutil.Process(win32process.GetWindowThreadProcessId(hit)[1]).name().casefold() not in _START_SHELLS:
                        return finish('UNCONFIRMED','APP_RESULT_OCCLUDED')
                except Exception:return finish('UNCONFIRMED','APP_RESULT_CHANGED')
                self._check('UIA_BUTTON_INVOKE')
                if not self._shell_focus():return finish('UNCONFIRMED','SEARCH_FOCUS_CHANGED')
                try:pattern=node.GetInvokePattern()
                except Exception:pattern=None
                if pattern and getattr(pattern,'pattern',None):
                    try:pattern.Invoke(waitTime=0)
                    except Exception:pass  # dispatch may have occurred; never repeat
                    return finish('DISPATCHED','OPEN_BUTTON_INVOKED' if route=='OPEN_BUTTON' else 'LOCAL_APP_RESULT_ACTIVATED_ONCE',True)
                # Enter is valid on a focused result, or the selected result
                # when the matching search edit actually has keyboard focus.
                focused=bool(node.HasKeyboardFocus)
                enter_ok=focused or (route=='APP_ROW' and self._selected(node) and self._query_has_focus(auto))
                if not enter_ok and node.IsKeyboardFocusable:
                    self._check('UIA_FOCUS')
                    try:node.SetFocus()
                    except Exception:return finish('UNCONFIRMED','APP_RESULT_FOCUS_UNCONFIRMED')
                    fresh=self._result_nodes(auto)
                    if len(fresh)!=1 or fresh[0][0]!=expected or not self._shell_focus():
                        return finish('UNCONFIRMED','APP_RESULT_CHANGED')
                    enter_ok=bool(fresh[0][1].HasKeyboardFocus)
                if not enter_ok:return finish('UNCONFIRMED','APP_RESULT_NOT_ACTUATABLE')
                self._check('HOTKEY')
                if not self._shell_focus():return finish('UNCONFIRMED','SEARCH_FOCUS_CHANGED')
                active=fresh[0][1] if fresh and fresh[0][0]==expected else node
                if not (active.HasKeyboardFocus or (route=='APP_ROW' and self._selected(active) and self._query_has_focus(auto))):
                    return finish('UNCONFIRMED','APP_RESULT_FOCUS_UNCONFIRMED')
                try:self.effector.send_hotkey(['enter'])
                except Exception:pass  # uncertain dispatch, no repeat
                return finish('DISPATCHED','LOCAL_APP_RESULT_ENTER_ONCE',True)
        return finish('UNCONFIRMED',self._search_diagnostics['code'])

    def wait_app(self):
        end=min(self.budget.deadline_monotonic,time.monotonic()+12.)
        while time.monotonic()<end:
            self.budget.check_active()
            window=self.observe_app()
            if window:return window
            time.sleep(.15)
        return None


def _process_aumid(pid):
    """Read package application identity for a process, if Windows exposes it."""
    import ctypes
    from ctypes import wintypes
    try:
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        kernel.GetApplicationUserModelId.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.UINT),wintypes.LPWSTR]
        kernel.GetApplicationUserModelId.restype=wintypes.LONG
        h=kernel.OpenProcess(0x1000,False,pid)
        if not h:return ''
        try:
            length=wintypes.UINT()
            if kernel.GetApplicationUserModelId(h,ctypes.byref(length),None)!=122 or not 0<length.value<=512:return ''
            buf=ctypes.create_unicode_buffer(length.value)
            return buf.value if kernel.GetApplicationUserModelId(h,ctypes.byref(length),buf)==0 else ''
        finally:kernel.CloseHandle(h)
    except Exception:return ''


def open_application_via_start(app,eye,effector,budget,on_step=None):
    """Reusable Start search; a catalog is not required to locate a live result."""
    from causal_trajectory import WindowsAppResolver
    from execution_authority import require_action_allowed
    require_action_allowed('OPEN_APP');budget.check_active()
    target,receipt=resolve_start_application(app,budget.check_active)
    if target is None and receipt['binding']=='MISSING':
        budget.check_active()
        target=live_search_reference(app)
        if target:receipt['source']='LIVE_SEARCH_REFERENCE'
    summary=f"Catálogo: {receipt['primary_count']} entradas iniciais"
    if receipt['secondary_count'] is not None:summary+=f", {receipt['secondary_count']} complementares"
    summary+=f" · {receipt['binding']} · {receipt['source']}."
    if target is None:
        code={'AMBIGUOUS':'START_APP_AMBIGUOUS','INVALID_LABEL':'START_APP_INVALID_LABEL'}.get(receipt['binding'],'START_APP_MISSING')
        return {'status':'TARGET_REQUIRED','code':code,'reply':summary+' Nenhum alvo verificável; nenhuma entrada enviada.',
                'dispatched':False,'goal_verified':False,'app_catalog':receipt}
    lock=WindowsAppResolver._start_menu_lock
    if not lock.acquire(blocking=False):return {'status':'BUSY','code':'START_BUSY','reply':'Outra busca está em curso.','dispatched':False,'goal_verified':False}
    try:
        result=execute_start_app_skill(target,_StartAppAdapter(target,eye,effector,budget),budget.check_active,on_step)
        result['app_catalog']=receipt
        result['reply']=summary+'\n'+result['reply']
        return result
    finally:lock.release()


def retrieve_start_app_candidates(text,rows,limit=4):
    """Retrieve actual installed label references; never choose an operation."""
    from intent_grounding import canonical_app,APP_ALIASES
    from intent_translation import literal_span
    candidates=[]
    for row in rows:
        name=row.get('name');identity=row.get('id')
        if not isinstance(name,str) or not isinstance(identity,str):continue
        aliases=(name,*APP_ALIASES.get(canonical_app(name),()))
        evidence=next((span for label in sorted(set(aliases),key=len,reverse=True)
                       if len(label)>=3 and (span:=literal_span(text,label)) is not None),None)
        if evidence is None:continue
        bound=bind_start_app(evidence,rows)
        if not bound or bound['id']!=identity:continue
        candidates.append({'name':name,'evidence':evidence})
    # Longer literal evidence is retrieval relevance, not evidence of intent.
    candidates.sort(key=lambda r:(-len(r['evidence']),r['name'].casefold()))
    return candidates[:limit]


def retrieve_app_references(text,limit=4):
    """Literal language references, not evidence of installation or intent."""
    from intent_grounding import APP_ALIASES
    from intent_translation import literal_span
    candidates=[]
    for aliases in APP_ALIASES.values():
        evidence=next((span for label in sorted(aliases,key=len,reverse=True)
                       if len(label)>=3 and (span:=literal_span(text,label)) is not None),None)
        if evidence is not None:candidates.append({'name':evidence,'evidence':evidence,'unverified':True})
    candidates.sort(key=lambda r:(-len(r['evidence']),r['name'].casefold()))
    return candidates[:limit]


def app_choice_schema(candidates):
    return {'type':'object','additionalProperties':False,'required':['decision','candidate'],
            'properties':{'decision':{'type':'string','enum':['open','other','uncertain']},
                          'candidate':{'type':'integer','enum':[-1,*range(len(candidates))]}}}


def app_choice_prompt(text,candidates):
    import json
    menu=[{'id':i,'app':r['name'],'ref':r['evidence'],'installed':not r.get('unverified',False)} for i,r in enumerate(candidates)]
    return ('Decida pelo significado se o usuário solicita abrir um aplicativo local. '
            'Os itens abaixo são referências de aplicativos; installed=false significa instalação não confirmada, que será verificada antes da ação. '
            'open: escolher id do aplicativo solicitado; other/uncertain: -1. '
            'Não confunda pergunta, negação, site, múltiplas tarefas ou outro objetivo com abrir aplicativo. '
            'Não planeje passos internos (a habilidade de abertura já os contém). '
            'Apenas JSON decision e candidate. '+json.dumps({'pedido':text,'apps':menu},ensure_ascii=False,separators=(',',':')))


def validate_app_choice(raw,text,candidates):
    import json
    from intent_grounding import ground_plan
    from intent_translation import literal_span,question_request
    try:
        value=json.loads(raw)
    except (ValueError,TypeError):return None,'INVALID_APP_CHOICE'
    if type(value) is not dict or set(value)!={'decision','candidate'} or type(value['candidate']) is not int:return None,'INVALID_APP_CHOICE'
    decision,index=value['decision'],value['candidate']
    if decision in ('other','uncertain') and index==-1:return {'status':decision.upper()},'APP_CHOICE_ABSTAINED'
    if decision!='open' or not 0<=index<len(candidates) or question_request(text):return None,'INVALID_APP_CHOICE'
    target=candidates[index]['evidence']
    if not literal_span(text,target):return None,'APP_EVIDENCE_NOT_LITERAL'
    try:
        # A typed plan proposed by the model; this check rejects a mismatch,
        # an omitted compound operation or an explicitly negated invocation.
        from system_intent import validate_native_plan
        proposal={'status':'execute','steps':[{'op':'open_application','evidence':target}]}
        plan,code=validate_native_plan(json.dumps(proposal),text)
    except (ValueError,TypeError):return None,'APP_TARGET_UNBOUND'
    if not plan or plan.get('status')!='READY':return None,code
    return plan,'APP_CHOICE_VALIDATED'
