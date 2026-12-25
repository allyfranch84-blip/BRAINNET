# ==============================================================================
# BRAINNET V8 - SISTEMA OPERACIONAL COGNITIVO
# MODULO: context_capture.py
# FUNCAO: Extracao ultrarrapida de contexto da janela ativa e sensor DWM de Menu Iniciar.
# ==============================================================================

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import time
import psutil
from typing import Any, Dict, List, Tuple

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
DWMWA_CLOAKED = 14

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetForegroundWindow.argtypes = []

user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]

user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]

kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]

kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]

user32.IsIconic.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]

user32.IsZoomed.restype = wintypes.BOOL
user32.IsZoomed.argtypes = [wintypes.HWND]

# HWND and HRESULT must not use ctypes' implicit C-int ABI on Windows x64.
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


def _start_surface_state(rows, enum_ok):
    """Use independent ownership, compositor and on-screen evidence, not a class-name guess."""
    plausible = [r for r in rows if r["visible"] and not r["iconic"] and r["size_ok"]]
    confirmed = [r for r in plausible if r["dwm_hr"] == 0 and r["cloaked"] == 0
                 and r["hits"] >= (1 if r["foreground"] else 2)]
    if enum_ok and len(confirmed) == 1:
        return {"state": "OPEN", "hwnd": confirmed[0]["hwnd"], "reason": "HOST_DWM_HIT_TEST"}
    if not enum_ok or len(confirmed) > 1:
        return {"state": "UNKNOWN", "hwnd": None, "reason": "ENUM_OR_MULTIPLE"}
    if any(r["dwm_hr"] != 0 or r["cloaked"] == 0 for r in plausible):
        return {"state": "UNKNOWN", "hwnd": None, "reason": "HOST_NOT_EXPOSED_OR_DWM_UNKNOWN"}
    return {"state": "CLOSED", "hwnd": None, "reason": "NO_EXPOSED_START_HOST"}



class ContextCapture:
    """Extrator de contexto com sensor nativo DWM do Menu Iniciar."""

    __slots__ = ("_path_buf", "_path_size")

    def __init__(self) -> None:
        self._path_buf = ctypes.create_unicode_buffer(1024)
        self._path_size = wintypes.DWORD(1024)

    def observe_start_menu(self):
        """One fresh bounded Win32 observation. No input, screenshot or LLM."""
        rows = []
        process_cache = {}
        foreground = user32.GetForegroundWindow()
        foreground_root = user32.GetAncestor(foreground, 2) if foreground else None
        failed = False
        foreground_shell = 'UNKNOWN'

        def read_window(hwnd, _):
            nonlocal failed, foreground_shell
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if not pid.value:
                    return True
                if pid.value not in process_cache:
                    # QueryFullProcessImageNameW normally works; the existing
                    # Windows resolver uses psutil when identifying a shell host.
                    name = ""
                    proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
                    if proc:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            size = wintypes.DWORD(1024)
                            if kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                                name = os.path.basename(buf.value).casefold()
                        finally:
                            kernel32.CloseHandle(proc)
                    if not name:
                        try:
                            name = psutil.Process(pid.value).name().casefold()
                        except (psutil.Error, OSError):
                            pass
                    process_cache[pid.value] = name
                name = process_cache[pid.value]
                if hwnd == foreground_root:
                    foreground_shell = ("START" if name == "startmenuexperiencehost.exe" else
                                        "SEARCH" if name in ("searchhost.exe", "searchapp.exe") else
                                        "OTHER" if name else "UNKNOWN")
                if name != "startmenuexperiencehost.exe":
                    # An unidentified focused window is not proof of a closed menu.
                    if not name and hwnd == foreground_root:
                        failed = True
                    return True
                if len(rows) >= 16:
                    failed = True
                    return True
                cls = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls, 256)
                rect = RECT()
                rect_ok = bool(user32.GetWindowRect(hwnd, ctypes.byref(rect)))
                w, h = rect.right - rect.left, rect.bottom - rect.top
                size_ok = rect_ok and w > 150 and h > 200
                iconic = bool(user32.IsIconic(hwnd))
                cloaked = wintypes.DWORD()
                hr = int(dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)))
                hits = 0
                # Sample the interior, independently of the menu's visual style,
                # monitor origin, DPI and actual class. Never move the mouse.
                if size_ok and not iconic and hr == 0 and cloaked.value == 0:
                    for fx, fy in ((.5,.5),(.25,.25),(.75,.25),(.25,.75),(.75,.75)):
                        point = wintypes.POINT(rect.left + int(w*fx), rect.top + int(h*fy))
                        if not user32.MonitorFromPoint(point, 0):
                            continue
                        hit = user32.WindowFromPoint(point)
                        if hit and (hit == hwnd or user32.GetAncestor(hit, 2) == hwnd):
                            hits += 1
                if not rect_ok:
                    failed = True
                rows.append({"hwnd": int(hwnd), "class": cls.value, "visible": True,
                             "iconic": iconic, "foreground": hwnd == foreground_root,
                             "size_ok": size_ok, "dwm_hr": hr,
                             "cloaked": int(cloaked.value) if hr == 0 else None, "hits": hits})
            except Exception:
                failed = True
            return True

        callback = WNDENUMPROC(read_window)
        enum_ok = bool(user32.EnumWindows(callback, 0)) and not failed
        result = _start_surface_state(rows, enum_ok)
        # Keep only shell-class data, no titles, app paths, or UI text.
        result["candidates"] = rows
        result["foreground_shell"] = foreground_shell
        return result

    def start_menu_window(self):
        return self.observe_start_menu()["hwnd"]

    def is_start_menu_open(self):
        state = self.observe_start_menu()["state"]
        return True if state == "OPEN" else False if state == "CLOSED" else None

    def capture_foreground_context(self) -> Dict[str, Any]:
        t0 = time.perf_counter_ns()
        hwnd = user32.GetForegroundWindow()
        menu_aberto = self.is_start_menu_open()

        if not hwnd:
            return {
                "hwnd": 0,
                "title": "Menu Iniciar" if menu_aberto else "",
                "pid": 0,
                "process_name": "startmenuexperiencehost.exe" if menu_aberto else "desktop.exe",
                "executable_path": "",
                "window_rect": (0, 0, 0, 0),
                "start_menu_open": menu_aberto,
                "latency_ms": (time.perf_counter_ns() - t0) / 1_000_000,
            }

        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            title_buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title_buf, length + 1)
            window_title = title_buf.value
        else:
            window_title = "Sem Titulo"

        pid_val = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
        pid = pid_val.value

        proc_path = ""
        proc_name = "desconhecido.exe"
        if pid != 0:
            h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if h_proc:
                try:
                    self._path_size.value = 1024
                    if kernel32.QueryFullProcessImageNameW(
                        h_proc, 0, self._path_buf, ctypes.byref(self._path_size)
                    ):
                        proc_path = self._path_buf.value
                        proc_name = os.path.basename(proc_path).lower()
                finally:
                    kernel32.CloseHandle(h_proc)

        rect = RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            win_rect = (rect.left, rect.top, rect.right, rect.bottom)
        else:
            win_rect = (0, 0, 0, 0)

        if menu_aberto:
            window_title = "Menu Iniciar"
            proc_name = "startmenuexperiencehost.exe"

        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000
        return {
            "hwnd": hwnd,
            "title": window_title,
            "pid": pid,
            "process_name": proc_name,
            "executable_path": proc_path,
            "window_rect": win_rect,
            "start_menu_open": menu_aberto,
            "latency_ms": elapsed_ms,
        }

    def escanear_estado_janelas(self) -> List[Dict[str, Any]]:
        """
        [PROPRIOCEPÇÃO ESPACIAL WIN32 (<0.1ms)]:
        Mapeia todas as janelas do SO, identificando quem está em foco,
        quem está minimizado na barra de tarefas e quem está maximizado.
        """
        janelas: List[Dict[str, Any]] = []
        hwnd_foco_atual = user32.GetForegroundWindow()

        def enum_cb(hwnd: int, _: int) -> bool:
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    titulo = buf.value.strip()

                    # Ignora janelas utilitárias sem nome
                    if titulo and len(titulo) > 1:
                        pid = wintypes.DWORD()
                        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                        
                        is_min = bool(user32.IsIconic(hwnd))
                        is_max = bool(user32.IsZoomed(hwnd))
                        is_foco = (hwnd == hwnd_foco_atual)

                        janelas.append({
                            "hwnd": hwnd,
                            "pid": pid.value,
                            "titulo": titulo,
                            "em_foco": is_foco,
                            "minimizada": is_min,
                            "maximizada": is_max
                        })
            return True

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        return janelas
