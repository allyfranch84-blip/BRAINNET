"""Execution provenance and revocable authorization shared across async actions."""
from contextlib import contextmanager
import asyncio
from contextvars import ContextVar
from functools import wraps
import inspect
import logging
import threading

_background = ContextVar("brainnet_background", default=False)
_authorization = ContextVar("brainnet_authorization", default=None)
_command_token = ContextVar("brainnet_command_token", default=None)
_commands = set()
_browser_task_grants = set()
_browser_task_scope = ContextVar('brainnet_browser_task_scope', default=None)
_commands_lock = threading.Lock()
logger = logging.getLogger("BRAINNET_Authority")


def current_authorization():
    return _authorization.get()


def revoke_all_commands():
    with _commands_lock:
        tokens = list(_commands)
        for token in tokens:
            token.set()
        for grant in tuple(_browser_task_grants):
            grant.cancellation_event.set()
        _browser_task_grants.clear()
        return tokens


def current_command_token():
    return _command_token.get()


def command_authority(function):
    @wraps(function)
    def execute(*args, **kwargs):
        if _background.get():
            raise PermissionError("BLOQUEIO_DE_SEGURANCA: comando em background")
        if current_authorization() is not None:
            require_action_allowed("EXECUTE")
            return function(*args, **kwargs)
        token = threading.Event()
        with _commands_lock:
            _commands.add(token)
        marker = _command_token.set(token)
        try:
            with authorization_scope(token):
                return function(*args, **kwargs)
        finally:
            was_revoked = token.is_set()
            token.set()
            from owned_processes import release_processes
            if not was_revoked:
                release_processes(token)
            _command_token.reset(marker)
            with _commands_lock:
                _commands.discard(token)
    return execute


def require_action_allowed(action, is_background=False):
    if str(action).upper() in ("READ", "INSPECT", "CAPTURE_SCREEN", "EMERGENCY_STOP"):
        return
    if _browser_task_scope.get() is not None:
        raise PermissionError('BROWSER_TASK_NO_GENERIC_AUTHORITY')
    if is_background or _background.get():
        message = "BLOQUEIO_DE_SEGURANCA: Ação de escrita em background"
        logger.error("%s: %s", message, action)
        raise PermissionError(message)
    token = _authorization.get()
    if not isinstance(token, threading.Event):
        logger.error("BLOQUEIO_DE_SEGURANCA: Nenhuma autorização ativa para: %s", action)
        raise PermissionError("BLOQUEIO_DE_SEGURANCA: Nenhuma autorização ativa")
    if token.is_set():
        logger.error("BLOQUEIO_DE_SEGURANCA: Autorizacao revogada: %s", action)
        raise PermissionError("BLOQUEIO_DE_SEGURANCA: Autorizacao revogada")


@contextmanager
def authorization_scope(token):
    marker = _authorization.set(token)
    try:
        yield
    finally:
        _authorization.reset(marker)


def background_only(function):
    if inspect.iscoroutinefunction(function):
        @wraps(function)
        async def asynchronous(*args, **kwargs):
            marker = _background.set(True)
            try:
                return await function(*args, **kwargs)
            finally:
                _background.reset(marker)
        return asynchronous
    @wraps(function)
    def synchronous(*args, **kwargs):
        marker = _background.set(True)
        try:
            return function(*args, **kwargs)
        finally:
            _background.reset(marker)
    return synchronous


def authorized_trajectory(function):
    @wraps(function)
    async def execute(*args, **kwargs):
        inherited = current_authorization()
        supplied = kwargs.get("authorization_token")
        token = supplied if supplied is not None else inherited
        if not isinstance(token, threading.Event):
            raise PermissionError("BLOQUEIO_DE_SEGURANCA: Nenhuma autorização ativa valida")
        owns_token = supplied is not None and supplied is not inherited
        with authorization_scope(token):
            try:
                require_action_allowed("EXECUTE", kwargs.get("is_background", False))
                return await function(*args, **kwargs)
            except asyncio.CancelledError:
                # Cancellation invalidates the entire command, including queued work.
                token.set()
                raise
            finally:
                if owns_token:
                    token.set()
    return execute


def clear_after_command(function):
    @wraps(function)
    def execute(self, *args, **kwargs):
        require_action_allowed("EXECUTE")
        try:
            return function(self, *args, **kwargs)
        finally:
            self._clear_pending_actions()
    return execute

@contextmanager
def sovereign_idle_scope(idle_threshold_sec: float = 300.0):
    """Autoriza escrita em background APENAS se o usuário estiver ausente.
    Garante a Lâmina 4: a IA só toma a tela se o humano não estiver nela."""
    import ctypes
    from ctypes import wintypes
    
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        raise PermissionError("Falha ao checar ociosidade do Windows.")
        
    idle_ms = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
    if idle_ms < idle_threshold_sec * 1000:
        raise PermissionError(
            f"BLOQUEIO_DE_SEGURANCA: Ação de escrita em background bloqueada. "
            f"O usuário está ativo (idle: {idle_ms/1000:.1f}s)."
        )
        
    token = threading.Event()
    bg_marker = _background.set(False)  # Desativa o bloqueio de background temporariamente
    try:
        with authorization_scope(token):
            yield token
    finally:
        token.set()
        _background.reset(bg_marker)


# Experimental, in-memory approval; no model or chat endpoint can approve it.
from dataclasses import dataclass
import math
import time

@dataclass(frozen=True, slots=True)
class PhysicalMoveProposal:
    task_id: str
    proposal_id: str
    start: tuple
    target: tuple
    monitor: str
    monitor_rect: tuple
    tolerance: int
    deadline_monotonic: float
    max_distance: int = 10
    duration_ms: int = 0
    display_topology: tuple = ()

@dataclass(frozen=True, slots=True)
class RelativePhysicalMoveProposal:
    task_id: str
    proposal_id: str
    dx: int
    dy: int
    monitor: str
    monitor_rect: tuple
    safe_rect: tuple
    lab_hwnd: int
    lab_pid: int
    tolerance: int
    deadline_monotonic: float

_physical_approvals_lock = threading.Lock()
_physical_consumed = set()

class PhysicalMoveApproval:
    """One explicitly approved proposal; each attempted use consumes it."""
    def __init__(self, proposal):
        if type(proposal) not in (PhysicalMoveProposal, RelativePhysicalMoveProposal):
            raise ValueError('Proposta específica obrigatória')
        self.proposal = proposal
        self._lock = threading.Lock()
        self._state = 'PENDING_APPROVAL'
    def approve_explicitly(self, proposal_id):
        with self._lock:
            if self._state != 'PENDING_APPROVAL' or proposal_id != self.proposal.proposal_id or time.monotonic() >= self.proposal.deadline_monotonic:
                return False
            self._state = 'APPROVED'
            return True
    def cancel(self):
        with self._lock:
            if self._state not in ('PENDING_APPROVAL', 'APPROVED'):
                return False
            self._state = 'CANCELLED'
            return True
    def consume_relative(self, proposal, observation, region):
        """Consume once, then validate only backend-observed geometry and region evidence."""
        def blocked(code): return {'ok':False, 'code':code}
        with self._lock:
            if self._state == 'CONSUMED': return blocked('APPROVAL_ALREADY_CONSUMED')
            if self._state != 'APPROVED': return blocked('APPROVAL_MISSING')
            self._state = 'CONSUMED'
            with _physical_approvals_lock:
                if self.proposal.proposal_id in _physical_consumed: return blocked('APPROVAL_ALREADY_CONSUMED')
                _physical_consumed.add(self.proposal.proposal_id)
            p = self.proposal
            if type(p) is not RelativePhysicalMoveProposal or proposal != p: return blocked('PROPOSAL_MISMATCH')
            if type(p.deadline_monotonic) not in (int,float) or not math.isfinite(p.deadline_monotonic) or time.monotonic() >= p.deadline_monotonic: return blocked('APPROVAL_EXPIRED')
            if not p.task_id or not p.proposal_id or not p.monitor or type(p.lab_hwnd) is not int or p.lab_hwnd <= 0 or type(p.lab_pid) is not int or p.lab_pid <= 0:
                return blocked('PROPOSAL_MISMATCH')
            if type(p.dx) is not int or type(p.dy) is not int or not 0 < abs(p.dx)+abs(p.dy) <= 10 or type(p.tolerance) is not int or p.tolerance != 0:
                return blocked('PROPOSAL_MISMATCH')
            if not isinstance(p.safe_rect, tuple) or not isinstance(p.monitor_rect, tuple) or len(p.safe_rect)!=4 or len(p.monitor_rect)!=4 or any(type(v) is not int for v in (*p.safe_rect,*p.monitor_rect)):
                return blocked('PROPOSAL_MISMATCH')
            if not isinstance(observation,dict) or observation.get('status') != 'OBSERVED': return blocked('OBSERVATION_UNAVAILABLE')
            if observation.get('coordinate_space') != 'PHYSICAL': return blocked('COORDINATE_SPACE_MISMATCH')
            if observation.get('monitor') != p.monitor: return blocked('MONITOR_CHANGED')
            if tuple(observation.get('monitor_rect', ())) != p.monitor_rect: return blocked('MONITOR_GEOMETRY_CHANGED')
            if not isinstance(region,dict) or region.get('status') != 'VERIFIED' or region.get('coordinate_space') != 'PHYSICAL': return blocked('SAFE_REGION_UNVERIFIED')
            if (region.get('lab_hwnd'),region.get('lab_pid'),tuple(region.get('safe_rect', ()))) != (p.lab_hwnd,p.lab_pid,p.safe_rect): return blocked('SAFE_REGION_CHANGED')
            observed_at=region.get('observed_monotonic')
            if type(observed_at) not in (int,float) or not math.isfinite(observed_at) or not 0 <= time.monotonic()-observed_at <= 1.0: return blocked('SAFE_REGION_STALE')
            sl,st,sr,sb=p.safe_rect; ml,mt,mr,mb=p.monitor_rect
            if not (ml <= sl < sr <= mr and mt <= st < sb <= mb): return blocked('SAFE_REGION_UNVERIFIED')
            point = observation.get('cursor')
            controls = region.get('controls_rects')
            if not isinstance(point,(tuple,list)) or len(point)!=2 or any(type(v) is not int for v in point) or not isinstance(controls,list): return blocked('SAFE_REGION_UNVERIFIED')
            if any(not isinstance(c,(tuple,list)) or len(c)!=4 or any(type(v) is not int for v in c) or c[0]>=c[2] or c[1]>=c[3] for c in controls): return blocked('SAFE_REGION_UNVERIFIED')
            from capability_lab import bounded_linear_points
            try: points=bounded_linear_points(point,p.dx,p.dy,p.safe_rect)
            except ValueError: return blocked('CURSOR_OUTSIDE_SAFE_REGION')
            l,t,r,b=p.monitor_rect
            if any(not(l<=x<r and t<=y<b) for x,y in points): return blocked('MONITOR_BOUNDARY')
            if any(c[0]<=x<c[2] and c[1]<=y<c[3] for x,y in points for c in controls): return blocked('CONTROL_INTERSECTS_PATH')
            return {'ok':True,'code':'APPROVAL_CONSUMED','start':tuple(point),'target':points[-1]}

    def consume(self, proposal, observation):
        return self.consume_diagnostic(proposal, observation)['ok']

    def consume_diagnostic(self, proposal, observation):
        """Consume an approved proposal atomically; return only bounded diagnostics."""
        def blocked(code, category):
            return {'ok': False, 'code': code, 'category': category}
        with self._lock:
            if self._state == 'CONSUMED':
                return blocked('APPROVAL_ALREADY_CONSUMED', 'approval')
            if self._state != 'APPROVED':
                return blocked('APPROVAL_MISSING', 'approval')
            self._state = 'CONSUMED'
            with _physical_approvals_lock:
                if self.proposal.proposal_id in _physical_consumed:
                    return blocked('APPROVAL_ALREADY_CONSUMED', 'approval')
                _physical_consumed.add(self.proposal.proposal_id)
            p = self.proposal
            if time.monotonic() >= p.deadline_monotonic:
                return blocked('APPROVAL_EXPIRED', 'approval')
            if type(proposal) is not PhysicalMoveProposal or proposal != p:
                return blocked('PROPOSAL_MISMATCH', 'approval')
            if not p.task_id or not p.proposal_id or not p.monitor or type(p.tolerance) is not int or p.tolerance not in range(4):
                return blocked('PROPOSAL_MISMATCH', 'approval')
            if (not isinstance(p.start, tuple) or not isinstance(p.target, tuple) or not isinstance(p.monitor_rect, tuple)
                or len(p.start)!=2 or len(p.target)!=2 or len(p.monitor_rect)!=4
                or not all(type(v) is int for v in (*p.start, *p.target, *p.monitor_rect))):
                return blocked('PROPOSAL_MISMATCH', 'approval')
            if type(p.duration_ms) is not int or p.duration_ms not in (0, 300):
                return blocked('PROPOSAL_MISMATCH', 'approval')
            if type(p.max_distance) is not int or p.max_distance not in (10, 150) or not 0 < math.dist(p.start,p.target) <= p.max_distance:
                return blocked('PROPOSAL_MISMATCH', 'approval')
            l,t,r,b=p.monitor_rect
            if p.display_topology:
                from display_motor_geometry import segment_covered, monitor_at, valid_topology
                if (not valid_topology(p.display_topology) or p.duration_ms!=300
                        or monitor_at(p.start,p.display_topology)!=(p.monitor,p.monitor_rect)
                        or not segment_covered(p.start,p.target,p.display_topology)):
                    return blocked('DISPLAY_PATH_INVALID','geometry')
            elif not all(l <= point[0] < r and t <= point[1] < b for point in (p.start,p.target)):
                return blocked('PROPOSAL_MISMATCH', 'geometry')
            if not isinstance(observation, dict) or observation.get('status') != 'OBSERVED':
                return blocked('OBSERVATION_UNAVAILABLE', 'observation')
            if observation.get('coordinate_space') != 'PHYSICAL':
                return blocked('COORDINATE_SPACE_MISMATCH', 'geometry')
            if tuple(observation.get('cursor', ())) != p.start:
                return blocked('CURSOR_POSITION_CHANGED', 'observation')
            if observation.get('monitor') != p.monitor:
                return blocked('MONITOR_CHANGED', 'observation')
            if tuple(observation.get('monitor_rect', ())) != p.monitor_rect:
                return blocked('MONITOR_GEOMETRY_CHANGED', 'geometry')
            if p.display_topology and observation.get('display_topology')!=p.display_topology:
                return blocked('DISPLAY_TOPOLOGY_CHANGED','geometry')
            return {'ok': True, 'code': 'APPROVAL_CONSUMED', 'category': 'approval'}

_physical_move_scope = ContextVar('brainnet_physical_move_scope', default=None)
@contextmanager
def approved_physical_move_scope(proposal):
    marker = _physical_move_scope.set(proposal)
    try: yield
    finally: _physical_move_scope.reset(marker)

def require_specific_physical_move(x, y):
    require_action_allowed('MOVE_CURSOR')
    p = _physical_move_scope.get()
    if type(p) is not PhysicalMoveProposal or p.target != (x, y) or time.monotonic() >= p.deadline_monotonic:
        raise PermissionError('Aprovação física específica ausente ou expirada')


# Narrow browser continuation: never installed as generic command authority.
class BrowserResultGrant:
    """Host-issued one-shot permission for a single grounded search result."""
    def __init__(self, task_id, chat, tab_id, search_url, rank, rank_scope, deadline):
        self.task_id, self.chat, self.tab_id = task_id, chat, tab_id
        self.search_url, self.rank, self.rank_scope = search_url, rank, rank_scope
        self.deadline_monotonic = deadline
        self.cancellation_event = threading.Event()
        self._lock = threading.Lock()
        self._context = self._target = self._point = None
        self._phase = 'WAIT_SEARCH'
        self._dispatch_observed = False

    def live(self):
        if self.cancellation_event.is_set() or time.monotonic() >= self.deadline_monotonic:return False
        with _commands_lock:return self in _browser_task_grants and not self.cancellation_event.is_set()

    def check_active(self):
        if not self.live():
            raise PermissionError('BROWSER_TASK_REVOKED_OR_EXPIRED')

    def revoke(self):
        self.cancellation_event.set()
        with _commands_lock:
            _browser_task_grants.discard(self)

    def bind(self, context, target, point):
        from browser_goal_sequence import same_search
        from internal_browser import observed_link_policy
        from browser_local_motor import valid_point
        with self._lock:
            self.check_active()
            if (self._phase != 'WAIT_SEARCH' or context.get('tab_id') != self.tab_id
                    or context.get('kind') != 'NATIVE_TAB' or context.get('status') != 'LOADED'
                    or type(context.get('generation')) is not int or context['generation'] < 0
                    or not same_search(context.get('url'), self.search_url)
                    or target.get('sponsored') is True or target.get('new_tab') is True
                    or not valid_point(point)):
                raise PermissionError('BROWSER_TASK_TARGET_MISMATCH')
            url, reason = observed_link_policy(target.get('href'))
            if reason or not url or url != target.get('url'):
                raise PermissionError('BROWSER_TASK_TARGET_POLICY')
            self._context = (context['url'], context['generation'])
            self._target = target['href']
            self._point = tuple(point[k] for k in ('x','y','width','height'))
            self._phase = 'BOUND'

    def note_native_click_dispatch(self, key, url, generation, href, event_count):
        """Only the native PointerJob reports queued button transitions.

        This is dispatch evidence, not a delivered click or loaded destination.
        """
        with self._lock:
            if (self._phase!='CLICK_CLAIMED' or key!=self.tab_id
                    or (url,generation)!=self._context or href!=self._target
                    or type(event_count) is not int or event_count!=2):
                return False
            self._dispatch_observed=True
            return True

    def click_dispatch_observed(self):
        with self._lock:
            return self._dispatch_observed

    def claim_native(self, action, key, payload):
        """Called once at native ingress, before thread handoff. No generic token."""
        with self._lock:
            self.check_active()
            if (action != 'pointer_job_start' or key != self.tab_id
                    or not isinstance(payload,dict) or self._context !=
                    (payload.get('expected_url'),payload.get('expected_generation'))
                    or payload.get('cancel_event') is not self.cancellation_event
                    or self._point is None):
                raise PermissionError('BROWSER_TASK_SCOPE_MISMATCH')
            x,y,w,h=self._point
            if (payload.get('width'),payload.get('height'))!=(w,h):
                raise PermissionError('BROWSER_TASK_POINT_MISMATCH')
            mode=payload.get('mode')
            if self._phase=='BOUND' and mode=='pointer_path':
                from browser_pointer_gesture import validate_path
                points=payload.get('points')
                if (not validate_path(points,w,h) or points[-1]!=[x,y]
                        or payload.get('expected_link') is not None
                        or payload.get('expected_field') is not None
                        or payload.get('allow_expected_popup') or payload.get('expected_sponsored')):
                    raise PermissionError('BROWSER_TASK_PATH_MISMATCH')
                self._phase='PATH_CLAIMED'
            elif self._phase=='PATH_CLAIMED' and mode=='pointer_event':
                if (payload.get('gesture')!='click_esquerdo'
                        or (payload.get('x'),payload.get('y'))!=(x,y)
                        or payload.get('expected_link')!=self._target
                        or payload.get('expected_field') is not None
                        or payload.get('allow_expected_popup') or payload.get('expected_sponsored')):
                    raise PermissionError('BROWSER_TASK_CLICK_MISMATCH')
                self._phase='CLICK_CLAIMED'
            else:
                raise PermissionError('BROWSER_TASK_EFFECT_ALREADY_CLAIMED')
            return self


def issue_browser_result_grant(task_id, chat, tab_id, search_url, rank, rank_scope):
    """Only the active registered human command may issue this bounded grant."""
    from internal_browser import public_initial_url
    token=current_command_token()
    require_action_allowed('BROWSER_NAVIGATE')
    if (not isinstance(task_id,str) or not task_id or not isinstance(chat,str) or not chat
            or not isinstance(tab_id,str) or not tab_id or type(rank) is not int
            or not 1<=rank<=10 or rank_scope not in ('all','unmarked')):
        raise PermissionError('BROWSER_TASK_INVALID')
    url=public_initial_url(search_url)
    with _commands_lock:
        if token is not current_authorization() or token not in _commands or token.is_set():
            raise PermissionError('BROWSER_TASK_COMMAND_REQUIRED')
        if len(_browser_task_grants)>=4:
            raise PermissionError('BROWSER_TASK_CAPACITY')
        grant=BrowserResultGrant(task_id,chat,tab_id,url,rank,rank_scope,time.monotonic()+60)
        _browser_task_grants.add(grant)
        return grant


def current_browser_result_grant():
    return _browser_task_scope.get()


@contextmanager
def browser_result_scope(grant):
    if type(grant) is not BrowserResultGrant or current_authorization() is not None:
        raise PermissionError('BROWSER_TASK_ISOLATED_GRANT_REQUIRED')
    with _commands_lock:
        if grant not in _browser_task_grants:
            raise PermissionError('BROWSER_TASK_GRANT_UNREGISTERED')
    grant.check_active()
    marker=_browser_task_scope.set(grant)
    try:yield
    finally:_browser_task_scope.reset(marker)
