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

def execute_start_menu(*,is_open,press_start,check_active,authorize,suspend_focus,clock=None,sleep=None):
    """Idempotent bounded native action; no typing, clicking or app launch."""
    import time
    clock=clock or time.monotonic;sleep=sleep or time.sleep
    def reply(status,message,dispatched=False,verified=False):
        return {'status':status,'reply':message,'dispatched':dispatched,'goal_verified':verified,
                'logs':[],'semantic_learning_blocked':True,'operational_route':'NATIVE_START_MENU'}
    check_active();authorize('HOTKEY')
    initial=is_open()
    if initial is True:return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
    if initial is not False:return reply('TARGET_REQUIRED','Não confirmei o estado do menu Iniciar. Não pressionei a tecla Windows.')
    suspend_focus(3.)
    check_active();authorize('HOTKEY')
    # Recheck immediately before the one toggle. Opening an already-open
    # menu would close it; never repeat the key to chase uncertain state.
    before=is_open()
    if before is True:return reply('EFFECT_VERIFIED','O menu Iniciar do Windows já está aberto.',verified=True)
    if before is not False:return reply('TARGET_REQUIRED','O estado do menu Iniciar mudou. Não pressionei a tecla Windows.')
    press_start()
    deadline=clock()+2.5
    while clock()<deadline:
        check_active()
        if is_open() is True:return reply('EFFECT_VERIFIED','Abri o menu Iniciar do Windows e confirmei que está visível.',True,True)
        sleep(.1)
    return reply('GOAL_UNVERIFIED','Pressionei a tecla Windows uma vez, mas não consegui confirmar o menu Iniciar aberto. Não repeti a ação.',True)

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
