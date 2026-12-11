"""Explicit monitor-limited continuous observation; never a motor route."""
import re


def command(bridge, text, budget):
    def reply(data):
        import json
        return {'status': data['status'], 'reply': 'Visão periférica contínua (sem interpretação semântica): '+json.dumps(data, ensure_ascii=False),
                'visual_continuity': data, 'semantic_learning_blocked': True, 'logs': [], 'dispatched': False}

    raw = ' '.join(text.casefold().split())
    kernel = bridge._kernel
    manager = getattr(kernel, 'visual_attention', None)
    worker = getattr(manager, '_continuous_vision', None)
    if raw in ('/visao continua', '/visao continua status'):
        return reply(worker.snapshot() if worker else {'status': getattr(kernel,'_genesis_startup_status','IDLE')})
    if raw == '/visao continua parar':
        cancel=getattr(kernel,'_genesis_cancel',None)
        if cancel is not None:cancel.set()
        kernel._genesis_startup_status='STOPPED'
        return reply(worker.stop() if worker else {'status': 'STOPPED'})
    match = re.fullmatch(r'/visao continua iniciar ([0-9]{1,2}) ([0-9]{1,3}) ([0-9]{1,2})', raw)
    if not match:
        return {'status': 'TARGET_REQUIRED', 'reply': 'Use /visao continua iniciar MONITOR FPS SEGUNDOS (1–120 FPS, 1–60 s), status ou parar.',
                'semantic_learning_blocked': True, 'logs': [], 'dispatched': False}
    number, fps, seconds = map(int, match.groups())
    if not (1 <= number <= 99 and 1 <= fps <= 120 and 1 <= seconds <= 60):
        return reply({'status': 'INVALID_CAPTURE_BUDGET'})
    from foveal_readout import monitor_rect
    present = getattr(kernel, 'perceptual_present', None)
    if present is None or budget is None:
        return reply({'status': 'UNAVAILABLE'})
    budget.check_active()
    rect = monitor_rect(present.snapshot(), number)
    if rect is None:
        return reply({'status': 'TARGET_REQUIRED'})
    try:
        manager = kernel.get_foveal_attention()
        capture = getattr(kernel.vision, 'capture_screen_region', None)
    except Exception:
        return reply({'status': 'UNAVAILABLE'})
    if manager.allow_capture is not True or not callable(capture):
        return reply({'status': 'AUTHORIZATION_REQUIRED'})

    def valid():
        return manager.allow_capture is True and monitor_rect(present.snapshot(), number) == rect

    budget.check_active()
    # A manual bounded session takes precedence over a pending startup only.
    if worker is None:
        cancel=getattr(kernel,'_genesis_cancel',None)
        if cancel is not None:cancel.set()
    try:
        result = manager.continuous_vision().start(rect=rect, capture=capture, valid=valid,
                                                   seconds=seconds, fps=fps, authorized=True)
    except ValueError:
        return reply({'status': 'INVALID_CAPTURE_BUDGET'})
    return reply(result)
