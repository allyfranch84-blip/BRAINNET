"""Literal OS launch intents. No fuzzy app substitution and no side effects."""
import re

PHYSICAL = r"\b(?:arm[aá]rio|papel|geladeira|boca|chuveiro|torneira|sof[aá]|cama|luz|l[aâ]mpada|mesa|cadeira|copo|prato|garfo|faca|panela|fog[aã]o|micro-ondas|tv|televis[aã]o|ventilador|ar-condicionado)\b"

def is_unqualified_physical_door(text):
    return bool(re.fullmatch(r'\s*(?:abra|abre|abrir|inicie)\s+(?:a\s+)?porta\s*[.!]?\s*', str(text), re.I))


def app_process_names(target):
    name = str(target).casefold().removesuffix(".exe").strip()
    name = {"bloco de notas": "notepad", "editor de texto": "notepad", "calculadora": "calc", "calculator": "calc", "calculatorapp": "calc", "win32calc": "calc", "vscode": "code", "paint": "mspaint", "krita": "krita", "lightroom": "lightroom"}.get(name, name)
    roots = {"calc", "calculator", "calculatorapp", "win32calc"} if name == "calc" else {name}
    return {variant for root in roots for variant in (root, root + ".exe")}


def find_app_window_by_title(target):
    """Read-only fallback for visible Calculator UWP top-level windows."""
    import win32gui
    import win32process
    name = str(target).casefold().removesuffix(".exe").strip()
    if name not in ("calc", "calculator", "calculatorapp", "calculadora"):
        return None
    matches = []
    def inspect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if any(word in title.casefold() for word in ("calculadora", "calculator")):
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            matches.append({"hwnd": hwnd, "pid": pid, "title": title})
    win32gui.EnumWindows(inspect, None)
    return matches[0] if matches else None


def hosted_app_window(target, hwnd=None):
    """Bind a generic UWP frame to its app through child HWND owners, not titles."""
    import psutil
    import win32gui
    import win32process
    names, found = app_process_names(target), []
    def inspect(frame, _):
        if not win32gui.IsWindow(frame):
            return
        _, host_pid = win32process.GetWindowThreadProcessId(frame)
        try:
            if psutil.Process(host_pid).name().casefold() != "applicationframehost.exe":
                return
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return
        def child(candidate, _):
            _, pid = win32process.GetWindowThreadProcessId(candidate)
            try:
                name = psutil.Process(pid).name().casefold()
                if name in names and psutil.pid_exists(pid):
                    found.append({"pid": host_pid, "process_name": "applicationframehost.exe", "hwnd": frame,
                                  "app_pid": pid, "app_process_name": name})
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return
        win32gui.EnumChildWindows(frame, child, None)
    if hwnd:
        inspect(hwnd, None)
    else:
        win32gui.EnumWindows(inspect, None)
    return found[0] if found else None


def find_app_process(target):
    import psutil
    if not target:
        return None
    names = app_process_names(target)
    hosts = False
    for process in psutil.process_iter(["pid", "name"]):
        try:
            hosts = hosts or str(process.info.get("name", "")).casefold() == "applicationframehost.exe"
            if str(process.info.get("name", "")).casefold() in names and psutil.pid_exists(process.info["pid"]) and process.status() not in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                return {"pid": process.info["pid"], "process_name": process.info["name"]}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return hosted_app_window(target) if hosts else None


def has_system_terms(text):
    text = str(text).casefold()
    return bool(re.search(r"menu iniciar|start menu|gridcraft|pesquise no pc|(?:^|\b)(?:abra|abre|abrir|inicie|execute)\s", text))


def is_web_navigation(text):
    text = str(text).casefold()
    return bool(re.search(r"\b(?:brave|thorium|chrome|edge|navegador)\b", text)
                and re.search(r"\b(?:pesquise|pesquisar|busque|buscar)\b", text)
                and not re.search(r"menu iniciar|start menu|no pc|no computador", text))


def start_menu_open_request(text):
    """One explicit OS-surface goal; never a web entity or application search."""
    if not isinstance(text,str) or len(text)>120:return False
    q=' '.join(text.casefold().split()).rstrip('.!').strip()
    return bool(re.fullmatch(r'(?:abra|abre|abrir|mostre|exiba) (?:o )?(?:menu iniciar|menu início|menu inicio|start menu)(?: do windows)?',q))

def start_menu_click_request(text):
    """Bind one explicit click + Start-opening goal, independent of an LLM.
    This is a restricted OS capability, not a general language parser.
    """
    if not isinstance(text,str) or not 1<=len(text)<=120 or '?' in text or '\n' in text or '\r' in text:return False
    import unicodedata
    q=unicodedata.normalize('NFD',text.casefold()).encode('ascii','ignore').decode()
    words=q.strip().rstrip('.!').replace(',',' ').split()
    if words[:2]==['por','favor']:words=words[2:]
    if words[-2:]==['por','favor']:words=words[:-2]
    if not words or words[0] not in ('clique','clicar','clica'):return False
    words=words[1:]
    # Method and purpose are separate; don't swallow additional operations.
    if words[:1] in (['no'],['na'],['em'],['o'],['a']):words=words[1:]
    if words[:1]==['botao']:words=words[1:]
    if words[:1] in (['para'],['de']):
        words=words[1:]
        if words[:1] not in (['abrir'],['mostrar'],['exibir']):return False
        words=words[1:]
    elif words[:2] in (['que','abre'],['que','mostra'],['que','exibe']):words=words[2:]
    if words[:1] in (['o'],['do']):words=words[1:]
    explicit_windows=words[-2:]==['do','windows']
    if explicit_windows:words=words[:-2]
    return words in (['menu','iniciar'],['menu','inicio'],['start','menu']) or (explicit_windows and words==['iniciar'])


def start_menu_goal(text):
    if start_menu_click_request(text):return 'invoke'
    if start_menu_open_request(text):return 'hotkey'
    return None


def start_button_candidate(rows,pid,taskbar_rect):
    """Strict independent Win32/UIA identity; no assumed coordinates."""
    matches=[]
    for row in rows:
        if (row.get('process_id')!=pid or row.get('control_type')!='ButtonControl'
                or row.get('is_enabled') is not True or row.get('is_offscreen') is not False
                or row.get('is_password') is not False or not row.get('runtime_id')):continue
        name=' '.join(str(row.get('name') or '').casefold().split())
        if name not in ('start','iniciar'):continue
        r=row.get('rect')
        if not isinstance(r,(list,tuple)) or len(r)!=4 or any(type(v) is not int for v in r):continue
        l,t,x,y=r;a,b,c,d=taskbar_rect
        if not (a<=l<x<=c and b<=t<y<=d):continue
        matches.append((tuple(row['runtime_id']),row.get('automation_id'),name,tuple(r)))
    return matches[0] if len(matches)==1 else None


def invoke_start_button(bridge,budget,is_open,suspend_focus):
    """Activate a unique current native Start button, never a guessed pixel.
    Returns None if not dispatched, 'already_open', or 'invoked' even if the
    provider disconnected during invocation; the caller verifies the goal.
    """
    import win32gui,win32process,psutil
    import uiautomation as auto
    from visual_attention import preview_displays
    from desktop_own_cursor import _button_at
    from execution_authority import require_action_allowed
    hwnd=win32gui.FindWindow('Shell_TrayWnd',None)
    if not hwnd or not win32gui.IsWindowVisible(hwnd):return None
    pid=win32process.GetWindowThreadProcessId(hwnd)[1]
    proc=psutil.Process(pid)
    if proc.name().casefold()!='explorer.exe':return None
    started=proc.create_time()
    rect=tuple(win32gui.GetWindowRect(hwnd))
    with auto.UIAutomationInitializerInThread():
        budget.check_active()
        rows=bridge._kernel.eye.scan_uia_properties(hwnd,max_controls=300,max_depth=20,include_sensitive=True)
        candidate=start_button_candidate(rows,pid,rect)
        if candidate is None:return None
        runtime,identity,name,box=candidate
        point=((box[0]+box[2])//2,(box[1]+box[3])//2)
        displays=[d for d in preview_displays() if d['left']<=point[0]<d['left']+d['width']
                  and d['top']<=point[1]<d['top']+d['height']]
        if len(displays)!=1:return None
        def valid(actual):
            return bool(actual and actual[0][:3]==(hwnd,pid,started)
                        and actual[1]==runtime and actual[2]==identity
                        and actual[3].casefold()==name and tuple(actual[4])==box)
        actual,node=_button_at(auto,displays[0],point)
        if not valid(actual):return None
        pattern=node.GetInvokePattern()
        if not pattern or not getattr(pattern,'pattern',None):return None
        suspend_focus(5.)
        budget.check_active()
        require_action_allowed('UIA_BUTTON_INVOKE')
        state=is_open()
        if state is True:return 'already_open'
        if state is not False:return None
        # Move only our virtual cursor; the actual click is the native Invoke.
        move=getattr(bridge,'_move_desktop_cursor',None)
        if callable(move):
            moved=move('point',point)
            if moved.get('status')!='EFFECT_VERIFIED':return None
        # Bind again after focus/observation; use the freshly resolved node.
        actual,node=_button_at(auto,displays[0],point)
        if not valid(actual):return None
        pattern=node.GetInvokePattern()
        if not pattern or not getattr(pattern,'pattern',None):return None
        budget.check_active()
        require_action_allowed('UIA_BUTTON_INVOKE')
        try:pattern.Invoke(waitTime=0)
        except Exception:pass  # outcome uncertain: observe, never retry
        return 'invoked'


def execute_start_menu(*,is_open,press_start,check_active,authorize,suspend_focus,clock=None,sleep=None,activation='hotkey',visual=None):
    """Idempotent bounded native action; no typing, clicking or app launch."""
    import time
    clock=clock or time.monotonic;sleep=sleep or time.sleep
    def reply(status,message,dispatched=False,verified=False):
        return {'status':status,'reply':message,'dispatched':dispatched,'goal_verified':verified,
                'logs':[],'semantic_learning_blocked':True,'operational_route':'NATIVE_START_MENU',
                'activation_method':activation}
    if activation not in ('hotkey','invoke'):raise ValueError('activation')
    authority='UIA_BUTTON_INVOKE' if activation=='invoke' else 'HOTKEY'
    check_active();authorize(authority)
    initial=is_open()
    if initial is True:return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
    if initial is not False:return reply('TARGET_REQUIRED','Não confirmei o estado do menu Iniciar. Não enviei entrada.')
    suspend_focus(8.)
    check_active();authorize(authority)
    # Recheck immediately before the one toggle. Opening an already-open
    # menu would close it; never repeat the key to chase uncertain state.
    before=is_open()
    if before is True:return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
    if before is not False:return reply('TARGET_REQUIRED','O estado do menu Iniciar mudou. Não enviei entrada.')
    if visual is not None:visual.begin()
    check_active();authorize(authority)
    dispatch=press_start()
    if activation=='invoke':
        if dispatch=='already_open':return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
        if dispatch!='invoked':return reply('TARGET_REQUIRED','Não confirmei um botão Iniciar acessível e único na barra de tarefas. Nenhuma ativação enviada; não substituí por teclado.')
    deadline=clock()+6.0
    visual_deadline=clock()+2.4
    native_now=False
    receipt=None
    while clock()<deadline:
        check_active()
        if visual is not None:
            visual.sample()
            receipt=visual.receipt()
        # Observe the full short transition window even if UIA/DWM already
        # reports success: a second settled state may be a loss of focus.
        if visual is not None and clock()<visual_deadline and not visual.invalid:
            sleep(.15)
            continue
        native_now=is_open() is True
        if receipt and receipt['status'] in ('RETURNED_TO_BASELINE','MULTIPLE_STABLE_CHANGES','UNSTABLE'):
            if not native_now:
                result=reply('VISUAL_EFFECT_UNCERTAIN','A tela mudou novamente ou ainda está em movimento. Não repeti a ação.',True)
                result['visual_transition']=receipt
                return result
        if native_now:
            result=reply('EFFECT_VERIFIED',('Ativei o botão Iniciar por acessibilidade (UIA)' if activation=='invoke' else 'Abri o menu Iniciar pela tecla Windows')+' e confirmei que está visível.',True,True)
            if receipt:result['visual_transition']=receipt
            return result
        if receipt and receipt['status']=='ONE_STABLE_CHANGE':
            result=reply('VISUAL_TRANSITION_OBSERVED','A tela mudou e estabilizou após a entrada. O efeito visual foi observado, sem confirmar ainda a identidade da superfície.',True)
            result['visual_transition']=receipt
            return result
        if visual is not None and clock()>=visual_deadline and receipt and receipt['status']!='UNAVAILABLE':
            break
        sleep(.1)
    result=reply('GOAL_UNVERIFIED',('Solicitei a ativação nativa do botão Iniciar uma vez' if activation=='invoke'
        else 'Pressionei a tecla Windows uma vez')+', mas não consegui confirmar o menu Iniciar aberto. Não repeti a ação.',True)
    if receipt:result['visual_transition']=receipt
    return result

def system_launch_target(text):
    text = " ".join(str(text).strip().split())
    if re.search(PHYSICAL, text, re.I) or is_unqualified_physical_door(text):
        return None
    if re.search(r"menu iniciar|start menu", text, re.I):
        match = re.search(r"\b(?:digite|escreva|pesquise|procure|busque)\s+(?:por\s+)?(.+)", text, re.I)
        if not match:
            match = re.fullmatch(
                r"(?:abra|abre|abrir|inicie)\s+(?:(?:o|a)\s+)?"
                r"([\w .+-]{1,120}?)\s+(?:pelo|via|usando o)\s+menu iniciar(?: do windows)?[.!]?",
                text, re.I)
            if match and re.search(r"\b(?:e|depois|sem|nao|n\u00e3o)\b", match.group(1), re.I):
                return None
    else:
        match = re.match(r"^(?:(?:abra|abre|abrir|inicie|execute|feche|fechar|encerre|encerrar|mate|matar|finalize|minimize|minimizar|maximize|maximizar|restaure|restaurar)\s+(?:(?:o|a)\s+)?|(?:pesquise|procure|busque)\s+no\s+(?:pc|computador)\s+(?:por\s+)?)(.+)", text, re.I)
    if not match:
        return None
    target = match.group(1).strip()
    quoted = re.match(r'''^["'“](.+?)["'”]''', target)
    if quoted:
        target = quoted.group(1)
    else:
        target = re.split(r"\s+e\s+|\s+(?:aperte|pressione|tecle)\b|[;…]", target, maxsplit=1, flags=re.I)[0]
    target = target.strip(" .,!?:'\"“”")
    if not target or len(target) > 120 or target.casefold() in ("isso", "aquilo", "algo", "alguma coisa", "processo", "aplicativo", "app", "programa", "menu iniciar"):
        return None
    if re.search(r"[<>|`\r\n]", target):
        return None
    target = target.casefold()
    return {"note pad": "notepad"}.get(target, target)


def application_matches(target, process_name, title):
    target = str(target).casefold().removesuffix(".exe").strip()
    process = str(process_name).casefold().removesuffix(".exe")
    if not target:
        return False
    if process in ("searchhost", "searchapp", "startmenuexperiencehost"):
        return False
    if any(name in process for name in ("whatsapp", "discord", "telegram")) and target not in process:
        return False
    aliases = {"bloco de notas": "notepad", "editor de texto": "notepad"}
    if process == aliases.get(target, target):
        return True
    titles = [target, "bloco de notas"] if target == "notepad" else [target]
    return any(re.search(r"(?:^|[-—–|]\s*)" + re.escape(name) + r"(?:\s*[-—–|]|$)", str(title).casefold()) for name in titles)


def system_sequence(text):
    """Compile a bounded native sequence using already known effects.
    Unrecognized dependent steps must never be silently dropped.
    """
    if not isinstance(text,str) or not 1<=len(text)<=200 or '?' in text or any(c in text for c in ('\r','\n','"',"'")):return None
    from conversation_router import normalize
    source=normalize(text).strip().rstrip('.!')
    clauses=re.split(r'\s*(?:;|\be depois\b|\be em seguida\b|\bdepois\b|\be\b)\s*',source)
    if len(clauses)<2:return None
    first=start_menu_goal(clauses[0])
    if first is None:return None
    if len(clauses)!=2:return None
    words=clauses[1].split()
    if not words or words[0] not in ('clique','clicar','clica','selecione','selecionar'):return None
    target=words[1:]
    if target[:1] in (['em'],['nas'],['na'],['no'],['as']):target=target[1:]
    if target[:2]==['botao','de']:target=target[2:]
    if native_label_match(' '.join(target),NATIVE_PLAN_OPS['open_settings_from_start'][1]) is None:return None
    return {'status':'READY','steps':[{'capability':'open_start_menu','activation':first},
                                      {'capability':'open_settings_from_start','activation':'invoke'}]}

def execute_system_sequence(plan,run,check_active):
    receipts=[]
    steps=plan.get('steps') or ()
    if plan.get('status')!='READY' or len(steps)!=2:
        return {'status':'CLARIFICATION_REQUIRED','reply':plan.get('reason','Plano nativo não confirmado.')+' Nenhuma etapa executada.',
                'logs':[],'dispatched':False,'goal_verified':False,'semantic_learning_blocked':True}
    for step in steps:
        check_active()
        result=run(step)
        verified=result.get('status')=='EFFECT_VERIFIED' and result.get('goal_verified') is True
        receipts.append({'step':step,'status':result.get('status','UNCONFIRMED'),'goal_verified':verified,
                         'dispatched':result.get('dispatched'),'reply':result.get('reply',''),
                         'visual_transition':result.get('visual_transition'),'planner_feedback':result.get('planner_feedback')})
        # One stable visual change permits a new read-only target search, not
        # an automatic click or the assertion that the Start menu was proven.
        visual_next=(step['capability']=='open_start_menu' and result.get('status')=='VISUAL_TRANSITION_OBSERVED'
                     and (result.get('visual_transition') or {}).get('status')=='ONE_STABLE_CHANGE')
        if (result.get('planner_feedback') or {}).get('decision')=='stop':break
        if not verified and not visual_next:break
    done=sum(r['goal_verified'] for r in receipts)
    dispatched=None if any(r['dispatched'] is None for r in receipts) else any(r['dispatched'] is True for r in receipts)
    return {'status':'EFFECT_VERIFIED' if done==len(steps) else 'PARTIAL' if done else receipts[-1]['status'],
            'reply':f'Sequência nativa: {done}/{len(steps)} etapas verificadas.\n'+'\n'.join(r['reply'] for r in receipts)+
                    ('\nEtapas restantes não executadas.' if len(receipts)<len(steps) else ''),
            'logs':[],'dispatched':dispatched,'goal_verified':done==len(steps),
            'sequence_results':receipts,'semantic_learning_blocked':True,'operational_route':'NATIVE_SYSTEM_SEQUENCE'}


def _settings_label(value):
    import unicodedata
    return ' '.join(unicodedata.normalize('NFKD',str(value or '')).encode('ascii','ignore').decode().casefold().split())


def settings_candidates(rows,pid,rect,region=None):
    l,t,r,b=rect
    found=[]
    for row in rows:
        box=row.get('rect')
        if (row.get('process_id')!=pid or row.get('control_type') not in ('ButtonControl','ListItemControl','MenuItemControl')
                or row.get('is_enabled') is not True or row.get('is_offscreen') is not False
                or row.get('is_password') is not False or not row.get('runtime_id')
                or _settings_label(row.get('name')) not in ('configuracoes','settings')
                or not isinstance(box,(tuple,list)) or len(box)!=4):continue
        if not all(type(x) is int for x in box) or not(l<=box[0]<box[2]<=r and t<=box[1]<box[3]<=b):continue
        point=((box[0]+box[2])//2,(box[1]+box[3])//2)
        if region and not(region[0]<=point[0]<region[2] and region[1]<=point[1]<region[3]):continue
        found.append((tuple(row['runtime_id']),row.get('control_type'),_settings_label(row.get('name')),tuple(box)))
    return found


def invoke_settings_from_start(bridge,budget,transition=None):
    """Find the actual Settings control, including a newly exposed shell region.

    The temporal change is only a search hint. Never click the change centroid.
    """
    import time
    import win32gui,win32process,psutil
    import uiautomation as auto
    from execution_authority import require_action_allowed
    from focus_isolation import suspend_master_shell_focus
    context=bridge._kernel.context_engine
    def reply(status,message,dispatched=False,verified=False):
        return {'status':status,'reply':message,'dispatched':dispatched,'goal_verified':verified,'logs':[]}
    budget.check_active();require_action_allowed('UIA_BUTTON_INVOKE')
    hwnd=context.start_menu_window()
    region=None
    sent=False
    try:
        suspend_master_shell_focus(10.)
        roots={}
        if hwnd:
            roots[hwnd]=None
        elif transition and transition.get('status')=='ONE_STABLE_CHANGE':
            # Find actual shell controls from current points in the visual
            # region, rather than requiring a named Start window up front.
            areas=transition.get('regions') or []
            for area in areas[:4]:
                box=tuple(area.get('rect') or ())
                if len(box)!=4 or not all(type(x) is int for x in box):continue
                l,t,r,b=box
                if l>=r or t>=b:continue
                for x,y in ((.5,.5),(.25,.25),(.75,.25),(.25,.75),(.75,.75)):
                    hit=win32gui.WindowFromPoint((l+int((r-l)*x),t+int((b-t)*y)))
                    root=win32gui.GetAncestor(hit,2) or hit
                    if not root or root in roots or not win32gui.IsWindowVisible(root):continue
                    if win32gui.GetClassName(root) in ('Shell_TrayWnd','Shell_SecondaryTrayWnd','Progman','WorkerW'):continue
                    pid=win32process.GetWindowThreadProcessId(root)[1]
                    if psutil.Process(pid).name().casefold() in ('startmenuexperiencehost.exe','shellexperiencehost.exe','explorer.exe'):
                        roots[root]=box
        found=[]
        scanned=0
        for root,scope in list(roots.items())[:4]:
            budget.check_active()
            pid=win32process.GetWindowThreadProcessId(root)[1]
            proc=psutil.Process(pid)
            allowed=('startmenuexperiencehost.exe',) if scope is None else ('startmenuexperiencehost.exe','shellexperiencehost.exe','explorer.exe')
            if proc.name().casefold() not in allowed:continue
            started=proc.create_time()
            rect=tuple(win32gui.GetWindowRect(root))
            rows=bridge._kernel.eye.scan_uia_properties(root,max_controls=500 if scope is None else 256,max_depth=24,include_sensitive=True)
            scanned+=len(rows)
            for candidate in settings_candidates(rows,pid,rect,scope):
                found.append((root,scope,pid,started,rect,candidate))
        if len(found)!=1:return reply('TARGET_REQUIRED',f'Configurações: {len(found)} alvos válidos em {scanned} controles UIA de {len(roots)} superfícies. Nenhum clique enviado.')
        hwnd,region,pid,started,rect,(rid,typ,name,box)=found[0]
        point=((box[0]+box[2])//2,(box[1]+box[3])//2)
        def current():
            hit=win32gui.WindowFromPoint(point)
            return bool(hit and (win32gui.GetAncestor(hit,2) or hit)==hwnd
                and win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1]==pid
                and psutil.Process(pid).create_time()==started and tuple(win32gui.GetWindowRect(hwnd))==rect
                and (region is not None or context.start_menu_window()==hwnd))
        with auto.UIAutomationInitializerInThread():
            budget.check_active();require_action_allowed('UIA_BUTTON_INVOKE')
            if not current():return reply('TARGET_CHANGED','A superfície mudou antes da ação. Não ativei outro controle.')
            node=auto.ControlFromPoint(*point)
            for _ in range(6):
                if not node or node.ProcessId!=pid or node.IsPassword:return reply('TARGET_CHANGED','Alvo nativo mudou.')
                if tuple(node.GetRuntimeId())==rid:break
                node=node.GetParentControl()
            else:return reply('TARGET_CHANGED','Identidade do botão não reobservada.')
            bb=node.BoundingRectangle
            if (node.ControlTypeName!=typ or _settings_label(node.Name)!=name or not node.IsEnabled or node.IsOffscreen
                    or tuple(map(int,(bb.left,bb.top,bb.right,bb.bottom)))!=box):
                return reply('TARGET_CHANGED','Controle Configurações não revalidado.')
            pattern=node.GetInvokePattern()
            if not pattern or not getattr(pattern,'pattern',None):return reply('TARGET_REQUIRED','O controle Configurações não oferece ativação UIA.')
            budget.check_active();require_action_allowed('UIA_BUTTON_INVOKE')
            if not current():return reply('TARGET_CHANGED','A superfície não está mais disponível.')
            sent=True
            try:pattern.Invoke(waitTime=0)
            except Exception:pass
    except PermissionError:raise
    except Exception as exc:
        from adaptive_resource_controller import BudgetExhausted
        if isinstance(exc,BudgetExhausted):raise
        return reply('GOAL_UNVERIFIED' if sent else 'TARGET_REQUIRED','Não confirmei o controle Configurações ('+type(exc).__name__+'). Não repeti.',sent)
    deadline=time.monotonic()+4
    while time.monotonic()<deadline:
        budget.check_active()
        try:
            fg=win32gui.GetForegroundWindow()
            if fg and win32gui.IsWindowVisible(fg):
                pid=win32process.GetWindowThreadProcessId(fg)[1]
                if psutil.Process(pid).name().casefold()=='systemsettings.exe' or hosted_app_window('systemsettings',fg):
                    return reply('EFFECT_VERIFIED','Ativei Configurações no menu Iniciar e confirmei a janela do Windows em primeiro plano.',True,True)
        except Exception:pass
        time.sleep(.12)
    return reply('GOAL_UNVERIFIED','Solicitei Configurações uma vez, mas a janela não foi confirmada. Não repeti.',True)


def temporal_feedback_packet(result,next_goal=None):
    """Small local planner receipt. No raw image, OCR, or window text."""
    transition=result.get('visual_transition')
    if not isinstance(transition,dict):return None
    status=transition.get('status')
    if status not in ('ONE_STABLE_CHANGE','MULTIPLE_STABLE_CHANGES','RETURNED_TO_BASELINE','UNSTABLE','TRANSIENT_CHANGE','NO_CHANGE','UNAVAILABLE'):
        return None
    def number(k):
        value=transition.get(k)
        return max(0,min(100000,int(value))) if type(value) is int else 0
    regions=[]
    for row in (transition.get('regions') or [])[:4]:
        rect=row.get('rect')
        if type(row.get('monitor')) is int and isinstance(rect,(list,tuple)) and len(rect)==4 and all(type(x) is int for x in rect):
            regions.append({'monitor':row['monitor'],'rect':list(rect)})
    return {'observation':status,'stable_changes':number('stable_changes'),
            'changed_samples':number('changed_samples'),'samples':number('samples'),
            'regions':regions,'goal_verified':result.get('goal_verified') is True,
            'action_dispatched':result.get('dispatched') is True,
            'next_goal':next_goal if next_goal=='open_settings_from_start' else None}


def temporal_feedback_schema():
    return {'type':'object','properties':{'next':{'type':'string','enum':['inspect_next','reobserve','stop']}},
            'required':['next'],'additionalProperties':False}


def temporal_feedback_decision(text):
    import json
    try:row=json.loads(text)
    except (ValueError,TypeError):return None
    if type(row) is not dict or set(row)!= {'next'} or row['next'] not in ('inspect_next','reobserve','stop'):
        return None
    return row['next']


# Capability catalogue. The model selects operations; the binder accepts
# only evidence in the original request and never dispatches an action.
NATIVE_PLAN_OPS={
    'open_application':('start_search',(),()),
    'open_start_menu':('hotkey',('menu iniciar','menu inicio','start menu'),
                       ('abra','abrir','abre','mostre','mostrar','exiba','exibir','acesse','acessar')),
    'click_start_menu':('invoke',('menu iniciar','menu inicio','start menu','iniciar do windows'),
                        ('clique','clicar','clica','selecione','selecionar','abra','abrir','abre')),
    'open_settings_from_start':('invoke',('configuracoes','configuracao','settings','configuracoes do windows'),
                               ('clique','clicar','clica','selecione','selecionar','abra','abrir','abre','acesse','acessar','entre'))
}


def _one_edit(a,b):
    """At most one insertion/deletion/substitution or adjacent transposition."""
    if a==b:return True
    if min(len(a),len(b))<5 or abs(len(a)-len(b))>1:return False
    if len(a)==len(b):
        diff=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
        return len(diff)==1 or (len(diff)==2 and diff[1]==diff[0]+1 and a[diff[0]]==b[diff[1]] and a[diff[1]]==b[diff[0]])
    if len(a)>len(b):a,b=b,a
    return any(a==b[:i]+b[i+1:] for i in range(len(b)))


def native_label_match(value,aliases):
    """Bind a literal label to an existing capability; not an intent classifier."""
    from conversation_router import normalize
    value=normalize(value).split()
    for alias in aliases:
        parts=normalize(alias).split()
        if value==parts:return 'EXACT_LABEL'
    matches=[]
    for alias in aliases:
        parts=normalize(alias).split()
        if len(value)!=len(parts):continue
        diffs=[(a,b) for a,b in zip(value,parts) if a!=b]
        if len(diffs)==1 and _one_edit(*diffs[0]):matches.append(alias)
    return 'ONE_EDIT_LABEL' if len(matches)==1 else None


def native_surface_candidate(text):
    """Only retrieve a small specialist catalogue, never authorize execution."""
    from conversation_router import normalize
    if not isinstance(text,str) or not 1<=len(text.strip())<=1800 or text.lstrip().startswith('/'):return False
    tokens=normalize(text).split()
    labels=tuple(dict.fromkeys(NATIVE_PLAN_OPS['open_start_menu'][1]+NATIVE_PLAN_OPS['click_start_menu'][1]))
    return any(native_label_match(' '.join(tokens[i:i+n]).strip('.,;!?'),labels) is not None
               for n in (2,3) for i in range(max(0,len(tokens)-n+1)))


def native_app_candidate(text):
    """Retrieve the application planning catalogue, never select an action."""
    from intent_grounding import words,OPEN_CUES,mentioned_apps
    from browser_task_plan import resume_request
    if not isinstance(text,str) or not 1<=len(text.strip())<=1800 or text.lstrip().startswith('/') or '://' in text or resume_request(text):return False
    tokens=words(text)
    return bool(set(tokens)&OPEN_CUES and (mentioned_apps(text) or len(tokens)<=12))


def native_plan_schema():
    return {'type':'object','additionalProperties':False,'required':['status','steps'],
            'properties':{'status':{'type':'string','enum':['execute','other','uncertain']},
                          'steps':{'type':'array','maxItems':2,'items':{'type':'object','additionalProperties':False,
                              'required':['op','evidence'],'properties':{
                                  'op':{'type':'string','enum':list(NATIVE_PLAN_OPS)},
                                  'evidence':{'type':'string','maxLength':160},'target':{'type':'string','maxLength':120}}}}}}


def native_plan_prompt(text):
    import json
    return ('Planeje o pedido atual em português, pelo significado, mesmo com erro de digitação. '
            'Ferramentas: open_application = abrir aplicativo local instalado; é uma habilidade completa que pesquisa e abre, não decomponha em open_start_menu. Informe evidence como nome literal do aplicativo. '
            'open_start_menu = objetivo explícito de mostrar o menu Iniciar; click_start_menu = clique explícito no botão Iniciar ou abrir o menu com o mouse/cursor; nesse caso use somente click_start_menu, não open_start_menu seguido de click_start_menu, e copie a cláusula inteira; open_settings_from_start = ativar Configurações dentro do menu solicitado. Não use open_application para sites. '
            'Para pedido composto, gere cada etapa na ordem necessária. evidence: copie somente o nome literal do alvo (pode copiar a cláusula completa), sem corrigir a ortografia. '
            'Não transforme perguntas, negações, hipóteses ou pedidos fora das ferramentas em ações. Nesses casos use other ou uncertain e steps vazio. '
            'Responda apenas JSON status e steps, sem copiar nomes não presentes no pedido. '
            'Pedido: '+json.dumps(text,ensure_ascii=False))


def _bind_native_evidence(op,evidence):
    """Check selected operation against explicit user evidence, not whole-request regex."""
    from conversation_router import normalize
    if op not in NATIVE_PLAN_OPS:return None
    method,aliases,verbs=NATIVE_PLAN_OPS[op]
    words=normalize(evidence).strip().rstrip('.!').split()
    if words[:2]==['por','favor']:words=words[2:]
    if words[-2:]==['por','favor']:words=words[:-2]
    if not words or words[0] not in verbs:return None
    verb=words[0];words=words[1:]
    mouse_mode=False
    if op=='click_start_menu':
        for suffix in (['com','o','mouse'],['com','o','cursor'],['com','mouse'],['com','cursor'],['usando','o','mouse'],['usando','o','cursor']):
            if words[-len(suffix):]==suffix:
                words=words[:-len(suffix)];mouse_mode=True;break
        if verb in ('abra','abrir','abre') and not mouse_mode:return None
    while words and words[0] in ('o','a','os','as','no','na','nas','nos','em','ao','na','do','da','um','uma'):
        words=words[1:]
    if op=='click_start_menu':
        if words[:1]==['botao']:words=words[1:]
        if words[:2] in (['para','abrir'],['de','abrir'],['que','abre'],['que','mostra'],['para','mostrar']):
            words=words[2:]
        while words and words[0] in ('o','a','do','de'):words=words[1:]
    if op=='open_settings_from_start' and words[:2]==['botao','de']:words=words[2:]
    if op in ('open_start_menu','click_start_menu') and words[-2:]==['do','windows'] and len(words)>3:
        words=words[:-2]
    match=native_label_match(' '.join(words),aliases)
    return match if match else None


def validate_native_plan(raw,text):
    """Only a model-proposed, completely source-bound supported plan can execute."""
    import json
    from conversation_router import normalize
    from intent_translation import question_request,literal_span
    if not isinstance(raw,str) or len(raw)>2048:return None,'NATIVE_PLAN_INVALID'
    try:row=json.loads(raw)
    except (TypeError,ValueError):return None,'NATIVE_PLAN_INVALID'
    if type(row) is not dict or set(row)!={'status','steps'} or type(row['steps']) is not list:return None,'NATIVE_PLAN_INVALID'
    if row['status'] in ('other','uncertain') and not row['steps']:return {'status':row['status'].upper()},'NATIVE_PLAN_ABSTAINED'
    if row['status']!='execute' or not 1<=len(row['steps'])<=2:return None,'NATIVE_PLAN_INVALID'
    if question_request(text) or '?' in text or any(c in text for c in ('\r','\n','"',"'",'“','”')):
        return None,'NATIVE_PLAN_NON_COMMAND'
    if set(normalize(text).split()) & {'nao','nunca','jamais','evite','sem','talvez','se','como'}:
        return None,'NATIVE_PLAN_NON_COMMAND'
    offset=0;compiled=[];bindings=[]
    allowed_gap={'e','depois','em','seguida','entao','apos','por','favor'}
    for item in row['steps']:
        if type(item) is not dict or set(item) not in ({'op','evidence'},{'op','evidence','target'}):return None,'NATIVE_PLAN_INVALID'
        op,anchor=item['op'],item['evidence']
        if not isinstance(op,str) or op not in NATIVE_PLAN_OPS or not isinstance(anchor,str) or not anchor.strip():return None,'NATIVE_PLAN_INVALID'
        if literal_span(text,anchor) is None:return None,'NATIVE_EVIDENCE_NOT_LITERAL'
        pos=text.casefold().find(anchor.casefold(),offset)
        if pos<offset:return None,'NATIVE_EVIDENCE_ORDER'
        gap=normalize(text[offset:pos]).strip(' ,;.!').split()
        # The planner can emit a compact target span rather than repeat all
        # words. Bind its action to the original intervening positive clause;
        # this validation never selects the operation or invents a target.
        while gap and gap[0] in allowed_gap:gap.pop(0)
        clause=' '.join(gap+[anchor])
        if op=='open_application':
            from intent_grounding import ground_plan
            target=item.get('target') or anchor
            if len(row['steps'])!=1 or not isinstance(target,str) or not literal_span(anchor,target):return None,'NATIVE_TARGET_UNBOUND'
            try:grounded=ground_plan(text,{'status':'execute','steps':[{'action':'open_app','target':target}]})
            except (ValueError,TypeError):return None,'NATIVE_TARGET_UNBOUND'
            compiled.append({'capability':'open_application','activation':'start_search','target':grounded['steps'][0]['target']})
            bindings.append({'op':op,'label_match':'LITERAL_APP'})
        else:
            match=_bind_native_evidence(op,clause)
            if match is None:return None,'NATIVE_TARGET_UNBOUND'
            compiled.append({'capability':'open_start_menu' if op=='click_start_menu' else op,
                             'activation':NATIVE_PLAN_OPS[op][0]})
            bindings.append({'op':op,'label_match':match})
        offset=pos+len(anchor)
    if normalize(text[offset:]).strip(' ,;.!') not in ('','por favor'):return None,'NATIVE_EVIDENCE_INCOMPLETE'
    if compiled[0]['capability'] not in ('open_start_menu','open_application') or (len(compiled)==2 and (compiled[0]['capability']!='open_start_menu' or compiled[1]['capability']!='open_settings_from_start')):
        return None,'NATIVE_PLAN_DEPENDENCY'
    return {'status':'READY','steps':compiled,'bindings':bindings,'source':'LLM_NATIVE_PLAN'},'NATIVE_PLAN_VALIDATED'
