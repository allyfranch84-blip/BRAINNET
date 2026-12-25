"""Literal OS launch intents. No fuzzy app substitution and no side effects."""
import re

PHYSICAL = r"\b(?:arm[aá]rio|papel|geladeira|boca|chuveiro|torneira|sof[aá]|cama|luz|l[aâ]mpada|mesa|cadeira|copo|prato|garfo|faca|panela|fog[aã]o|micro-ondas|tv|televis[aã]o|ventilador|ar-condicionado)\b"

def is_unqualified_physical_door(text):
    return bool(re.fullmatch(r'\s*(?:abra|abre|abrir|inicie)\s+(?:a\s+)?porta\s*[.!]?\s*', str(text), re.I))


def app_process_names(target):
    name = str(target).casefold().removesuffix(".exe").strip()
    name = {"bloco de notas": "notepad", "editor de texto": "notepad", "calculadora": "calc", "paint": "mspaint", "krita": "krita", "lightroom": "lightroom"}.get(name, name)
    roots = {"calc", "calculator", "calculatorapp"} if name == "calc" else {name}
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


def execute_start_menu(*,is_open,press_start,check_active,authorize,suspend_focus,clock=None,sleep=None,activation='hotkey'):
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
    suspend_focus(5.)
    check_active();authorize(authority)
    # Recheck immediately before the one toggle. Opening an already-open
    # menu would close it; never repeat the key to chase uncertain state.
    before=is_open()
    if before is True:return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
    if before is not False:return reply('TARGET_REQUIRED','O estado do menu Iniciar mudou. Não enviei entrada.')
    dispatch=press_start()
    if activation=='invoke':
        if dispatch=='already_open':return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
        if dispatch!='invoked':return reply('TARGET_REQUIRED','Não confirmei um botão Iniciar acessível e único na barra de tarefas. Nenhuma ativação enviada; não substituí por teclado.')
    deadline=clock()+4.0
    while clock()<deadline:
        check_active()
        if is_open() is True:return reply('EFFECT_VERIFIED',('Ativei o botão Iniciar por acessibilidade (UIA)' if activation=='invoke' else 'Abri o menu Iniciar pela tecla Windows')+' e confirmei que está visível.',True,True)
        sleep(.1)
    return reply('GOAL_UNVERIFIED',('Solicitei a ativação nativa do botão Iniciar uma vez' if activation=='invoke'
        else 'Pressionei a tecla Windows uma vez')+', mas não consegui confirmar o menu Iniciar aberto. Não repeti a ação.',True)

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
