"""Read-only explicit-window UIA summary for the Chat bridge.

No focus changes, input, screenshots, model inference, or persistent state.
Windows inspection is lazy so deterministic contract tests run without Win32.
"""
from __future__ import annotations

from collections import Counter
import math
import os
import struct
import time

CONTROL_TYPES = frozenset({
    'AppBarControl', 'ButtonControl', 'CalendarControl', 'CheckBoxControl',
    'ComboBoxControl', 'CustomControl', 'DataGridControl', 'DataItemControl',
    'DocumentControl', 'EditControl', 'GroupControl', 'HeaderControl',
    'HeaderItemControl', 'HyperlinkControl', 'ImageControl', 'ListControl',
    'ListItemControl', 'MenuBarControl', 'MenuControl', 'MenuItemControl',
    'PaneControl', 'ProgressBarControl', 'RadioButtonControl', 'ScrollBarControl',
    'SemanticZoomControl', 'SeparatorControl', 'SliderControl', 'SpinnerControl',
    'SplitButtonControl', 'StatusBarControl', 'TabControl', 'TabItemControl',
    'TableControl', 'TextControl', 'ThumbControl', 'TitleBarControl',
    'ToolBarControl', 'ToolTipControl', 'TreeControl', 'TreeItemControl',
    'WindowControl',
})


def _valid_rect(rect):
    return (isinstance(rect, (tuple, list)) and len(rect) == 4 and
            all(type(v) is int and -(2 ** 31) <= v < 2 ** 31 for v in rect) and
            rect[0] < rect[2] and rect[1] < rect[3])


def inspect_window(hwnd: int):
    """Independently validate the native HWND/PID, process lifetime and rectangle."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    import psutil

    class RECT(ctypes.Structure):
        _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                    ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    if (not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or
            user32.GetAncestor(hwnd, 2) != hwnd):  # GA_ROOT: require a top-level window
        return None
    native_pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(native_pid))
    if not native_pid.value:
        return None
    proc = psutil.Process(native_pid.value)
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return {"hwnd": hwnd, "pid": native_pid.value, "started": proc.create_time(),
            "rect": (rect.left, rect.top, rect.right, rect.bottom)}


def _control_type(row):
    value = row.get("control_type")
    return value if isinstance(value, str) and value in CONTROL_TYPES else "Unknown"


def task_active(budget):
    """Read-only observers use the already bound task, if any."""
    from adaptive_resource_controller import current_task_budget
    try:
        return (current_task_budget.get() is budget
                and (budget is None or budget.check_active() is not False))
    except Exception:
        return False


def observation_fresh(started, now):
    """Shared validity bound for a single explicit UIA observation and its consumers."""
    return (type(started) in (int,float) and type(now) in (int,float)
            and math.isfinite(started) and math.isfinite(now)
            and 0 <= now-started <= 5.0)


def window_binding(value):
    """Freeze the relevant native identity, without retaining mutable callbacks."""
    if not isinstance(value,dict) or not _valid_rect(value.get('rect')):
        return None
    hwnd,pid,started=(value.get(k) for k in ('hwnd','pid','started'))
    if (type(hwnd) is not int or not 0<hwnd<2**(8*struct.calcsize('P'))
            or type(pid) is not int or not 0<pid<2**32
            or type(started) not in (int,float) or not math.isfinite(started) or started<=0):
        return None
    return {**{k:value.get(k) for k in ('hwnd','pid','started')},
            'rect':tuple(value['rect'])}


def scan_explicit_window(hwnd, pid, *, scanner, provider_available, inspector=None,
                         clock=time.perf_counter, keep_rows=False):
    """One bounded, explicitly selected read. Never returns UIA names or raw controls.

    Empty lists are ambiguous in the existing PerceptionEye API, so never claim
    OBSERVED on an empty response. The process/window lifetime is checked on both
    sides of the UIA call. This only validates an observation, not an action.
    keep_rows is for in-process fusion only; callers must not put names in chat.
    """
    from adaptive_resource_controller import current_task_budget
    budget = current_task_budget.get()
    started_at = clock()
    # The existing concept observer has a five-second validity window.
    # Use the same bound for explicit UIA receipts, not a provider timeout.
    def fresh():
        return observation_fresh(started_at, clock())
    result = {"status": "TARGET_INVALID", "hwnd": hwnd, "pid": pid,
              "control_count": None, "types": [], "examples": [],
              "execution_authorized": False}

    def done(status, reason=None):
        result["status"] = status
        if reason:
            result["reason"] = reason
        now=clock()
        elapsed=(now-started_at if type(now) in (int,float)
                 and type(started_at) in (int,float) else float('nan'))
        result["elapsed_ms"] = round(elapsed*1000,3) if math.isfinite(elapsed) and elapsed>=0 else None
        return result

    if (type(hwnd) is not int or type(pid) is not int or hwnd <= 0 or pid <= 0 or
            hwnd >= 2 ** (8 * struct.calcsize('P')) or pid >= 2 ** 32):
        return done("TARGET_INVALID", "HWND/PID inválidos")
    if pid == os.getpid():
        return done("TARGET_INVALID", "A própria sessão da BRAINNET não é um alvo externo")
    if not task_active(budget):
        return done("UNAVAILABLE", "Tarefa de observação interrompida")
    inspect = inspector if inspector is not None else inspect_window
    try:
        before = window_binding(inspect(hwnd))
    except Exception:
        return done("UNAVAILABLE", "Não foi possível inspecionar a janela")
    process_started = before.get("started") if isinstance(before, dict) else None
    if (not isinstance(before, dict) or before.get("hwnd") != hwnd or before.get("pid") != pid or
            type(process_started) not in (int, float) or not math.isfinite(process_started) or
            process_started <= 0 or not _valid_rect(before.get("rect"))):
        return done("TARGET_INVALID", "Identidade ou geometria da janela não confirmada")
    if not task_active(budget):
        return done("UNAVAILABLE", "Tarefa de observação interrompida")
    if not fresh():
        return done("OBSERVATION_EXPIRED", "Janela temporal da observação excedida")
    if not provider_available:
        return done("PROVIDER_UNAVAILABLE", "Biblioteca UIA indisponível")
    try:
        rows = scanner(hwnd, max_controls=100, include_sensitive=False)
        if not task_active(budget):
            return done("UNAVAILABLE", "Tarefa de observação interrompida")
        if not fresh():
            return done("OBSERVATION_EXPIRED", "Leitura UIA retornou fora da janela temporal")
        after = window_binding(inspect(hwnd))
    except Exception as exc:
        return done("UNAVAILABLE", "Leitura UIA indisponível: " + type(exc).__name__)
    if not task_active(budget):
        return done("UNAVAILABLE", "Tarefa de observação interrompida")
    if not fresh():
        return done("OBSERVATION_EXPIRED", "Revalidação retornou fora da janela temporal")
    if after != before:
        return done("CONTEXT_CHANGED", "Janela, processo ou geometria mudaram durante a leitura")
    if not isinstance(rows, list):
        return done("UNAVAILABLE", "Resposta UIA inválida")
    if len(rows) > 100:
        return done("UNAVAILABLE", "Leitura UIA excedeu limite de 100 elementos")
    if not rows:
        result["control_count"] = 0
        return done("EMPTY_OR_PROVIDER_UNAVAILABLE", "Lista vazia não comprova provedor funcional")
    valid = [x for x in rows if isinstance(x, dict) and
             (_control_type(x) != "Unknown" or _valid_rect(x.get("rect")))]
    result["control_count"] = len(rows)
    if not valid:
        return done("INSUFFICIENT_EVIDENCE", "Elementos sem tipo ou geometria utilizável")
    counts = Counter(_control_type(x) for x in valid)
    result["types"] = [{"type": kind, "count": count} for kind, count in counts.most_common(6)]
    for item in valid[:3]:
        rect = item.get("rect")
        safe_rect = list(rect) if _valid_rect(rect) else None
        result["examples"].append({"control_type": _control_type(item), "rect": safe_rect})
    if not task_active(budget):
        result.update(control_count=None, types=[], examples=[])
        return done("UNAVAILABLE", "Tarefa de observação interrompida")
    if not fresh():
        result.update(control_count=None, types=[], examples=[])
        return done("OBSERVATION_EXPIRED", "Evidência fora da janela temporal")
    if keep_rows is True:
        result["rows"] = rows
        result["_window_binding"] = before
    return done("OBSERVED")


def chat_reply(result):
    status = result["status"]
    if status == "OBSERVED":
        kinds = ", ".join(f"{item['type']} ({item['count']})" for item in result["types"])
        examples = "; ".join(f"{e['control_type']} {e['rect']}" for e in result["examples"])
        return (f"UIA OBSERVED: HWND {result['hwnd']}, PID {result['pid']}; "
                f"{result['control_count']} elementos; tipos: {kinds}; "
                f"exemplos: {examples}; latência {result['elapsed_ms']} ms. "
                "Somente leitura; nenhuma ação autorizada.")
    return (f"UIA {status}: HWND {result.get('hwnd')}, PID {result.get('pid')}; "
            f"{result.get('reason', 'sem evidência válida')}. "
            f"Latência {result['elapsed_ms']} ms. Nenhuma observação confirmada.")


def scan_explicit_concept(hwnd,pid,kind,*,scanner,provider_available,index,
                          check_active,scope_allowed,inspector=None,
                          clock=time.monotonic):
    """Reuse the explicit bounded UIA read and public H-MEM/MOAC contracts.
    Caller owns authorization; no capture, focus, model, memory initialization
    or action. Select a unique control category; never select the first match.
    """
    from ui_ontology import UIKind,kind_from_role
    from ui_scene_graph import build_scene_graph
    from perceptual_concept_bridge import recall_revalidated_kind
    from moac_conceptual_memory import PUBLIC_SCOPE
    from moac_vehicle import compose_perceived_public
    def done(status,reply='Conceito não confirmado; nenhuma ação executada.',**extra):
        return dict(status=status,reply=reply,logs=[],dispatched=False,
            action_authorized=False,goal_verified=False,identity_verified=False,
            facts_verified=False,semantic_learning_blocked=True,**extra)
    kinds=[k for k in UIKind if k is not UIKind.UNKNOWN and k.value.casefold()==kind]
    if len(kinds)!=1:return done('KIND_UNAVAILABLE')
    selected=kinds[0]
    if (type(hwnd) is not int or type(pid) is not int or hwnd<=0 or pid<=0
            or hwnd>=2**(8*struct.calcsize('P')) or pid>=2**32 or pid==os.getpid()):
        return done('TARGET_INVALID')
    if getattr(index,'read_only',False) is not True:return done('MEMORY_UNAVAILABLE')
    inspect=inspector if inspector is not None else inspect_window
    def active():
        if check_active() is False or scope_allowed() is not True:
            raise ValueError('CONTEXT_CHANGED')
    class NativeContextLost(Exception):
        """The requested native window is absent or has a different identity."""

    def identity():
        active()
        raw=inspect(hwnd)
        active()
        if raw is None:
            raise NativeContextLost()
        value=window_binding(raw)
        if value is None:
            raise ValueError('CONTEXT_CHANGED')
        if value['hwnd']!=hwnd or value['pid']!=pid:
            raise NativeContextLost()
        return dict(hwnd=hwnd,pid=pid,process_started=value['started'],
                    window_rect=value['rect'])
    try:
        start=clock()
        before=identity()
        if not observation_fresh(start,clock()):
            raise ValueError('CONTEXT_CHANGED')
        native_context_lost=False
        def checked_inspect(h):
            nonlocal native_context_lost
            try:
                current=identity()
                if current!=before:
                    raise NativeContextLost()
                if not observation_fresh(start,clock()):
                    raise ValueError('CONTEXT_CHANGED')
                return dict(hwnd=h,pid=pid,started=current['process_started'],
                            rect=current['window_rect'])
            except NativeContextLost:
                native_context_lost=True
                raise
        scan=scan_explicit_window(hwnd,pid,scanner=scanner,provider_available=provider_available,
                                  inspector=checked_inspect,keep_rows=True,clock=clock)
        rows=scan.pop('rows',None)
        scan.pop('_window_binding',None)
        if native_context_lost:
            return done('CONTEXT_CHANGED')
        if scan['status']!='OBSERVED':return done(scan['status'])
        if not isinstance(rows,list) or len(rows)>=100:return done('OBSERVATION_INCOMPLETE')
        def check():
            if identity()!=before:
                raise NativeContextLost()
            if not observation_fresh(start,clock()):
                raise ValueError('CONTEXT_CHANGED')
        check()
        # Do not let a discarded invalid rectangle hide an ambiguous category.
        matching=[r for r in rows if isinstance(r,dict)
                  and kind_from_role(_control_type(r))==selected]
        if len(matching)!=1:return done('TARGET_AMBIGUOUS' if matching else 'ELEMENT_UNAVAILABLE')
        if not _valid_rect(matching[0].get('rect')):return done('OBSERVATION_INCOMPLETE')
        # Geometry alone does not prove a control is on screen. Require the
        # provider's explicit visibility evidence and overlap with the window.
        # This is still a bounded UIA observation, not pixel-level visibility.
        row=matching[0]
        rect=row['rect']
        window=before['window_rect']
        if row.get('is_offscreen') is not False:
            return done('ELEMENT_VISIBILITY_UNCONFIRMED')
        if (max(rect[0],window[0])>=min(rect[2],window[2])
                or max(rect[1],window[1])>=min(rect[3],window[3])):
            return done('ELEMENT_VISIBILITY_UNCONFIRMED')
        # Only metadata enters the scene, not names, values, text or references.
        clean=[dict(control_type=_control_type(r),rect=tuple(r['rect']))
               for r in rows if isinstance(r,dict) and _valid_rect(r.get('rect'))]
        graph=build_scene_graph(app=before,frame={'coordinate_space':'screen_physical',
            'window_rect':before['window_rect']},uia=clean,observed_at=start)
        matches=[e for e in graph.elements if kind_from_role(e.role)==selected]
        if len(matches)!=1:return done('TARGET_AMBIGUOUS' if matches else 'ELEMENT_UNAVAILABLE')
        obs={'status':'OBSERVED','scene':graph.to_dict()}
        def binding():
            return dict(scope=PUBLIC_SCOPE,observation_id=graph.observation_id,app=identity())
        def recall(scope,value,**kw):
            return index.recall_evidenced(scope,value,source_kind='public',**kw)
        receipt=recall_revalidated_kind(obs,element_id=matches[0].element_id,
            observation_id=graph.observation_id,scope=PUBLIC_SCOPE,
            recall=recall,read_context=binding,check_active=active,
            scope_allowed=lambda s:s==PUBLIC_SCOPE and scope_allowed() is True,
            context_authorized=True,clock=clock)
        check()
        if receipt['status']!='CANDIDATES':return done(receipt['status'])
        result=compose_perceived_public(receipt,recall_public_evidence=index.recall_public_evidence,
                                       check_context=check)
        check()
        if result['status']!='PROPOSAL_REALIZED':return done(result['status'])
        reply=('Tipo de interface observado: '+selected.value+' (hipótese, não identidade verificada).\n\n'
               +result['text']+'\n\nFontes recuperadas (não verificadas como fatos):\n'
               +'\n'.join(result['sources']))
        check()
        return done('PERCEPTUAL_CONCEPT_READY',reply,structural_verified=True,
                    concept_kind=selected.value,source_urls=result['sources'],
                    inference_calls=0,scene_observations=1)
    except NativeContextLost:
        return done('CONTEXT_CHANGED')
    except Exception:
        return done('CONTEXT_OR_MEMORY_UNAVAILABLE')
