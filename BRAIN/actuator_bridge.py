"""
BRAINNET V8 - Actuator Bridge Subsystem (Windows 11 LTSC | Python 3.12)
Asynchronous hardware isolation bridge between Kernel 1 (Mind) and Kernel 2 (Body).
"""

from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from enum import IntEnum
import time
from typing import Any, Callable, Coroutine, Optional
import uuid
from execution_authority import authorization_scope, current_authorization, require_action_allowed
from wave_expression_action import observe_authorized_worker
from wave_task_context import current_wave_context


class CommandPriority(IntEnum):
    EMERGENCY = 0
    HIGH = 1
    NORMAL = 2
    BACKGROUND = 3


@dataclass(slots=True, frozen=True)
class CommandResult:
    cmd_id: str
    action: str
    status: str
    result: Any
    latency_ms: float
    error: Optional[str] = None
    queue_wait_ms: float = 0.0


@dataclass(slots=True, order=True)
class PrioritizedCommand:
    priority: int
    timestamp: float
    cmd_id: str = field(compare=False)
    action: str = field(compare=False)
    payload: dict[str, Any] = field(compare=False)
    timeout_sec: float = field(compare=False)
    fut: asyncio.Future[CommandResult] = field(compare=False)
    authorization_token: Any = field(default=None, compare=False)
    wave_context: Any = field(default=None, compare=False, repr=False)


class ActuatorBridge:
    """Isolated, concurrency-safe dispatch bus executing Kernel 1 intents on Kernel 2 hardware."""

    __slots__ = (
        "_effector",
        "_perception",
        "_queue",
        "_workers",
        "_running",
        "_inflight",
        "_lifecycle_lock",
        "_input_lock",
        "_sensor_sem",
        "_max_workers",
        "pointer_observer",
        "temporal_observer",
    )

    def __init__(
        self,
        effector_instance: Any = None,
        perception_instance: Any = None,
        max_workers: int = 4,
        max_queue_depth: int = 256,
    ) -> None:
        self._effector = effector_instance
        self._perception = perception_instance
        self._queue: asyncio.PriorityQueue[PrioritizedCommand] = asyncio.PriorityQueue(maxsize=max_queue_depth)
        self._workers: list[asyncio.Task[None]] = []
        self._running = False
        self._inflight = {}
        self._lifecycle_lock = asyncio.Lock()
        self._input_lock = asyncio.Lock()
        self._sensor_sem = asyncio.Semaphore(2)
        self._max_workers = max_workers
        self.pointer_observer = None
        self.temporal_observer = None

    async def start(self) -> None:
        async with self._lifecycle_lock:
            if self._running:
                return
            # A cancelled stop must not permit a second generation of workers.
            if self._workers:
                raise RuntimeError("ActuatorBridge shutdown not finalized.")
            self._running = True
            loop = asyncio.get_running_loop()
            for i in range(self._max_workers):
                task = loop.create_task(self._worker_loop(f"actuator_bridge_w{i}"))
                self._workers.append(task)

    @staticmethod
    def _abort_item(item):
        # Revoke writes before any native cleanup. Read-only items have no
        # reason to revoke an unrelated command's authorization.
        if item.action.lower() not in ("read", "inspect", "capture_screen", "emergency_stop"):
            token = item.authorization_token
            if token is not None:
                token.set()
        if not item.fut.done():
            item.fut.set_result(CommandResult(
                cmd_id=item.cmd_id, action=item.action, status="aborted",
                result=None, latency_ms=0.0,
                error="Bridge shutdown; effect not verified."))

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            if not self._running and not self._workers:
                return
            self._running = False
            # No awaits between closing admission, revoking and draining.
            for item in tuple(self._inflight.values()):
                self._abort_item(item)
            while True:
                try:
                    item = self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
                try:
                    self._abort_item(item)
                finally:
                    self._queue.task_done()
            for task in self._workers:
                task.cancel()
            # Physical workers retain their existing exclusive lock until
            # native cleanup returns. Never claim an effect was undone.
            await asyncio.gather(*self._workers, return_exceptions=True)
            self._workers.clear()

    async def dispatch(
        self,
        action: str,
        payload: dict[str, Any],
        priority: CommandPriority = CommandPriority.NORMAL,
        timeout_sec: float = 5.0,
    ) -> CommandResult:
        require_action_allowed(action, priority == CommandPriority.BACKGROUND)
        temporal_started = time.monotonic()
        if not self._running:
            raise RuntimeError("ActuatorBridge is offline.")

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[CommandResult] = loop.create_future()
        cmd_id = f"cmd_{uuid.uuid4().hex[:8]}"

        item = PrioritizedCommand(
            priority=int(priority),
            timestamp=time.perf_counter(),
            cmd_id=cmd_id,
            action=action,
            payload=payload,
            timeout_sec=timeout_sec,
            fut=fut,
            authorization_token=current_authorization(),
            wave_context=current_wave_context(),
        )

        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            return CommandResult(
                cmd_id=cmd_id,
                action=action,
                status="dropped",
                result=None,
                latency_ms=0.0,
                error="Bridge queue full; command dropped under high pressure.",
            )

        observer = self.pointer_observer
        pointer = action.startswith("mouse_") or action in ("right_click", "scroll", "ui_motor_target")
        if observer and pointer:
            target = (payload.get("x2"), payload.get("y2")) if action == "mouse_drag" else (payload.get("x"), payload.get("y"))
            observer({"id": cmd_id, "action": action, "target": target, "active": True})
        try:
            result = await fut
            if pointer and self.temporal_observer is not None:
                try:self.temporal_observer('motor',result.status.upper(),temporal_started,time.monotonic())
                except Exception:pass  # receipt only, not goal verification
            return result
        except asyncio.CancelledError:
            # A queued or in-flight write must not outlive its caller's authority.
            if action.lower() not in ("read", "inspect", "capture_screen", "emergency_stop"):
                token = item.authorization_token
                if token is not None:
                    token.set()
            raise
        finally:
            if observer and pointer:
                observer({"id": cmd_id, "active": False})

    async def _worker_loop(self, worker_name: str) -> None:
        while self._running:
            try:
                cmd_item = await self._queue.get()
            except asyncio.CancelledError:
                break

            self._inflight[worker_name] = cmd_item
            t0 = time.perf_counter_ns()
            queue_wait_ms = max(0.0, time.perf_counter() - cmd_item.timestamp) * 1000.0
            try:
                if cmd_item.fut.cancelled():
                    continue
                coro = self._execute_authorized(cmd_item)
                token = cmd_item.authorization_token
                is_write = cmd_item.action.lower() not in ("read", "inspect", "capture_screen", "emergency_stop")
                # wait_for waits for native cleanup; revoke at the deadline itself.
                timer = asyncio.get_running_loop().call_later(cmd_item.timeout_sec, token.set) if is_write and token is not None else None
                try:
                    exec_result = await asyncio.wait_for(coro, timeout=cmd_item.timeout_sec)
                finally:
                    if timer is not None:
                        timer.cancel()
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0

                if not cmd_item.fut.done():
                    cmd_item.fut.set_result(
                        CommandResult(
                            cmd_id=cmd_item.cmd_id,
                            action=cmd_item.action,
                            status="completed",
                            result=exec_result,
                            latency_ms=elapsed_ms,
                            queue_wait_ms=queue_wait_ms,
                        )
                    )
            except asyncio.TimeoutError:
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
                if not cmd_item.fut.done():
                    cmd_item.fut.set_result(
                        CommandResult(
                            cmd_id=cmd_item.cmd_id,
                            action=cmd_item.action,
                            status="timed_out",
                            result=None,
                            latency_ms=elapsed_ms,
                            error=f"Execution exceeded budget of {cmd_item.timeout_sec}s",
                            queue_wait_ms=queue_wait_ms,
                        )
                    )
            except Exception as ex:
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
                if not cmd_item.fut.done():
                    cmd_item.fut.set_result(
                        CommandResult(
                            cmd_id=cmd_item.cmd_id,
                            action=cmd_item.action,
                            status="failed",
                            result=None,
                            latency_ms=elapsed_ms,
                            error=str(ex),
                            queue_wait_ms=queue_wait_ms,
                        )
                    )
            finally:
                self._inflight.pop(worker_name, None)
                self._queue.task_done()

    async def clear_pending_actions(self) -> int:
        cleared = 0
        while True:
            try:
                item = self._queue.get_nowait()
            except asyncio.QueueEmpty:
                return cleared
            if not item.fut.done():
                item.fut.cancel()
            self._queue.task_done()
            cleared += 1

    @observe_authorized_worker
    async def _execute_authorized(self, item):
        with authorization_scope(item.authorization_token):
            require_action_allowed(item.action)
            return await self._route_execution(item.action, item.payload)

    @staticmethod
    def _invoke_actuator(action, operation, *args, **kwargs):
        require_action_allowed(action)
        return operation(*args, **kwargs)

    @staticmethod
    async def _complete_physical(operation, *args, **kwargs):
        """Keep the actuator lock until a native worker really ends on cancellation."""
        worker = asyncio.create_task(asyncio.to_thread(operation, *args, **kwargs))
        cancelled = False
        while True:
            try:
                result = await asyncio.shield(worker)
                break
            except asyncio.CancelledError:
                if worker.cancelled():
                    raise
                cancelled = True
        if cancelled:
            raise asyncio.CancelledError
        return result

    async def _route_execution(self, action: str, payload: dict[str, Any]) -> Any:
        require_action_allowed(action)
        match action:
            case "ui_observe_active":
                async with self._input_lock:
                    require_action_allowed(action)
                    from ui_motor_context import observe_active
                    return await self._complete_physical(observe_active, payload['window'], self._perception,
                        expected_foreground=payload['expected_foreground'], deadline=payload['deadline'])
            case "ui_motor_target":
                async with self._input_lock:
                    require_action_allowed(action)
                    from ui_motor_context import execute_target
                    return await self._complete_physical(execute_target, payload['window'], payload['step'],
                        self._perception, self._effector, task_id=payload['task_id'], deadline=payload['deadline'],
                        expected_cursor=payload['expected_cursor'], expected_foreground=payload['expected_foreground'])
            case "activate_ui_control":
                async with self._input_lock:
                    require_action_allowed(action)
                    from uia_control_executor import activate_ui_control
                    # Cancellation/timeout does not stop a native COM call. Keep
                    # the exclusive lock until the worker really terminates.
                    return await self._complete_physical(
                        activate_ui_control, payload.get('target'), payload.get('intent'),
                        value=payload.get('value'), baseline_input=payload.get('baseline_input'))
            case "mouse_move_relative":
                async with self._input_lock:
                    require_action_allowed(action)
                    from execution_authority import PhysicalMoveApproval, RelativePhysicalMoveProposal, PhysicalMoveProposal, approved_physical_move_scope
                    from capability_lab import observe_physical_monitor, observe_verified_safe_region
                    approval, proposal = payload.get('approval'), payload.get('proposal')
                    if type(approval) is not PhysicalMoveApproval or type(proposal) is not RelativePhysicalMoveProposal:
                        return {'status':'ACTION_BLOCKED', 'code':'APPROVAL_MISSING'}
                    def execute_relative_once():
                        require_action_allowed(action)
                        observation = observe_physical_monitor()
                        region = observe_verified_safe_region(proposal.lab_hwnd, proposal.lab_pid, proposal.safe_rect)
                        decision = approval.consume_relative(proposal, observation, region)
                        if not decision['ok']:
                            return {'status':'ACTION_BLOCKED','code':decision['code'], 'approval_consumed': True}
                        require_action_allowed(action)
                        resolved = PhysicalMoveProposal(proposal.task_id, proposal.proposal_id, decision['start'], decision['target'], proposal.monitor, proposal.monitor_rect, proposal.tolerance, proposal.deadline_monotonic)
                        try:
                            with approved_physical_move_scope(resolved):
                                ok = self._effector.mouse_move(*resolved.target, profile='physical_diagnostic', tolerance=resolved.tolerance)
                        except Exception as exc:
                            return {'status':'ACTION_FAILED','code':'ACTUATOR_FAILED','error_type':type(exc).__name__,'approval_consumed':True}
                        after = observe_physical_monitor()
                        point = after.get('cursor')
                        confirmed = (ok is True and after.get('status') == 'OBSERVED' and after.get('coordinate_space') == 'PHYSICAL'
                                     and after.get('monitor') == resolved.monitor and tuple(after.get('monitor_rect',())) == resolved.monitor_rect
                                     and point == resolved.target)
                        require_action_allowed(action)
                        return {'status':'EFFECT_VERIFIED' if confirmed else 'EFFECT_UNVERIFIED', 'approval_consumed':True,
                                'before':resolved.start,'target':resolved.target,'after':point}
                    return await self._complete_physical(execute_relative_once)
            case "mouse_move_physical":
                async with self._input_lock:
                    require_action_allowed(action)
                    from execution_authority import PhysicalMoveApproval, PhysicalMoveProposal, approved_physical_move_scope
                    from capability_lab import observe_physical_monitor
                    approval, proposal = payload.get('approval'), payload.get('proposal')
                    if type(approval) is not PhysicalMoveApproval or type(proposal) is not PhysicalMoveProposal:
                        return {'status': 'ACTION_BLOCKED', 'code': 'APPROVAL_MISSING', 'category': 'approval'}
                    def execute_once():
                        require_action_allowed(action)
                        observed = observe_physical_monitor()
                        decision = approval.consume_diagnostic(proposal, observed)
                        if not decision['ok']:
                            return {'status': 'ACTION_BLOCKED', **decision, 'approved_start': proposal.start,
                                    'observed_cursor': observed.get('cursor'), 'approved_monitor': proposal.monitor,
                                    'observed_monitor': observed.get('monitor'), 'approved_rect': proposal.monitor_rect,
                                    'observed_rect': observed.get('monitor_rect'), 'observed_space': observed.get('coordinate_space'),
                                    'observed_timestamp': observed.get('timestamp')}
                        require_action_allowed(action)
                        started = time.perf_counter()
                        try:
                            with approved_physical_move_scope(proposal):
                                ok = self._effector.mouse_move(*proposal.target, profile='physical_diagnostic', tolerance=proposal.tolerance)
                        except Exception as exc:
                            return {'status': 'ACTION_FAILED', 'code': 'ACTUATOR_FAILED', 'category': 'actuator',
                                    'error_type': type(exc).__name__, 'approval_consumed': True}
                        after = observe_physical_monitor()
                        point = after.get('cursor')
                        confirmed = (ok is True and after.get('status') == 'OBSERVED' and after.get('coordinate_space') == 'PHYSICAL'
                                     and after.get('monitor') == proposal.monitor
                                     and tuple(after.get('monitor_rect', ())) == proposal.monitor_rect and isinstance(point, (tuple,list))
                                     and len(point) == 2 and all(type(v) is int for v in point) and abs(point[0]-proposal.target[0]) <= proposal.tolerance
                                     and abs(point[1]-proposal.target[1]) <= proposal.tolerance)
                        require_action_allowed(action)
                        return {'status': 'EFFECT_VERIFIED' if confirmed else 'EFFECT_UNVERIFIED',
                                'code': 'EFFECT_VERIFIED' if confirmed else 'EFFECT_NOT_CONFIRMED',
                                'category': 'verification', 'approval_consumed': True,
                                'before': observed.get('cursor'), 'after': point, 'target': proposal.target,
                                'latency_ms': round((time.perf_counter()-started)*1000, 3)}
                    return await self._complete_physical(execute_once)
            case "mouse_cursor_input":
                # Reuse the native actuator while checking the observed cursor at dispatch.
                async with self._input_lock:
                    require_action_allowed(action)
                    from capability_lab import observe_physical_monitor
                    from effector import user32
                    expected = payload.get('expected')
                    step = payload.get('step')
                    from motor_intent import validate_plan
                    validate_plan({'status':'execute', 'steps':[step]})
                    if step['action'] not in ('click', 'scroll') or not isinstance(expected, dict):
                        raise ValueError('invalid cursor input')
                    def execute_cursor_input():
                        require_action_allowed(action)
                        current = observe_physical_monitor()
                        if (current.get('status') != 'OBSERVED' or current.get('coordinate_space') != 'PHYSICAL'
                                or any(current.get(key) != expected.get(key) for key in ('cursor','monitor','monitor_rect'))):
                            return {'status':'ACTION_BLOCKED','code':'CURSOR_CONTEXT_CHANGED'}
                        if any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4, 5, 6)):
                            return {'status':'ACTION_BLOCKED','code':'MOUSE_BUTTON_HELD'}
                        require_action_allowed(action)
                        sent = 0
                        if step['action'] == 'click':
                            ok = self._effector.mouse_click(step['button'], step['count'])
                            sent = step['count'] if ok is True else None
                        else:
                            # Send distinct wheel notches instead of one accumulated delta.
                            for index in range(step['count']):
                                if index:
                                    time.sleep(.18)
                                require_action_allowed(action)
                                fresh = observe_physical_monitor()
                                if (fresh.get('status') != 'OBSERVED' or fresh.get('coordinate_space') != 'PHYSICAL'
                                        or any(fresh.get(k) != expected.get(k) for k in ('cursor','monitor','monitor_rect'))
                                        or any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (1,2,4,5,6))):
                                    break
                                if self._effector.mouse_scroll(step['direction'], 1) is not True:
                                    break
                                sent += 1
                            ok = sent == step['count']
                        # SendInput acceptance is not proof of the application effect.
                        return {'status':'INPUT_SENT' if ok is True else 'EFFECT_UNVERIFIED',
                                'code':'INPUT_ACCEPTED' if ok is True else 'INPUT_NOT_CONFIRMED',
                                'requested_count':step['count'], 'sent_count':sent,
                                'cursor':current.get('cursor')}
                    return await self._complete_physical(execute_cursor_input)
            # Physical Actuator Layer (Exclusive Lock)
            case "mouse_move" | "mouse_click" | "mouse_click_at" | "right_click" | "scroll" | "send_text" | "hotkey" | "mouse_drag":
                async with self._input_lock:
                    require_action_allowed(action)
                    if self._effector is None:
                        raise ValueError("Effector subsystem not mounted.")
                    loop = asyncio.get_running_loop()
                    match action:
                        case "mouse_drag":
                            return await self._complete_physical(
                                self._invoke_actuator, action, self._effector.mouse_drag,
                                payload["x1"], payload["y1"], payload["x2"], payload["y2"],
                            )
                        case "mouse_click_at":
                            def move_and_click():
                                require_action_allowed(action)
                                if self._effector.mouse_move(payload["x"], payload["y"]) is not True:
                                    raise RuntimeError("Movimento do mouse falhou")
                                require_action_allowed(action)
                                return self._effector.mouse_click(payload.get("button", "left"), payload.get("count", 1))
                            return await self._complete_physical(move_and_click)
                        case "mouse_move":
                            return await self._complete_physical(
                                self._invoke_actuator, action, self._effector.mouse_move, payload.get("x", 0), payload.get("y", 0),
                                profile=payload.get("profile", "bezier"), tolerance=payload.get("tolerance", 0)
                            )
                        case "mouse_click":
                            return await self._complete_physical(
                                self._invoke_actuator, action,
                                self._effector.mouse_click,
                                payload.get("button", "left"),
                                payload.get("count", 1),
                            )
                        case "right_click":
                            return await self._complete_physical(self._invoke_actuator, action, self._effector.mouse_click, "right")
                        case "scroll":
                            return await self._complete_physical(
                                self._invoke_actuator, action, self._effector.mouse_scroll,
                                direction=payload.get("direction", "down"), clicks=payload.get("clicks", 1),
                            )
                        case "send_text":
                            return await self._complete_physical(
                                self._invoke_actuator, action, self._effector.send_text, payload.get("text", "")
                            )
                        case "hotkey":
                            return await self._complete_physical(
                                self._invoke_actuator, action, self._effector.send_hotkey, payload.get("keys", [])
                            )

            # Visual Sensor Layer (Shared Concurrency Limit)
            case "capture_screen":
                async with self._sensor_sem:
                    if self._perception is None:
                        raise ValueError("Perception subsystem not mounted.")
                    loop = asyncio.get_running_loop()
                    roi = payload.get("roi")
                    return await loop.run_in_executor(None, self._perception.capture, roi)

            # Failsafe Hardware Abort
            case "emergency_stop":
                async with self._input_lock:
                    # Clear pending commands in queue
                    while not self._queue.empty():
                        try:
                            item = self._queue.get_nowait()
                            if not item.fut.done():
                                item.fut.set_result(
                                    CommandResult(
                                        cmd_id=item.cmd_id,
                                        action=item.action,
                                        status="aborted",
                                        result=None,
                                        latency_ms=0.0,
                                        error="Aborted by emergency stop signal.",
                                    )
                                )
                            self._queue.task_done()
                        except asyncio.QueueEmpty:
                            break
                    return True

            case _:
                raise NotImplementedError(f"Unsupported actuator bridge command: {action}")
