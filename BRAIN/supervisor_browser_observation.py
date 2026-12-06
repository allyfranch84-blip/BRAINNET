"""Bounded structural observation: no raw text, URLs, values or pixels leave the kernel."""
import threading
import time
from types import SimpleNamespace

_CONCEPTS = frozenset(('message_composer', 'search_query', 'document_editor', 'form_field', 'text_entry'))
_EVIDENCE = frozenset(('text_entry', 'message_semantics', 'send_affordance', 'composition_tools', 'conversation_log', 'multiline', 'chat_interface_context', 'search_semantics', 'document_semantics', 'form_context'))


def observe_browser_structure(bridge, operation=None, classify=None):
    def unavailable(status):
        return {'status': status, 'pixels_observed': False, 'action_executed': False}

    host = getattr(bridge, '_embedded_browser', None)
    if host is None:
        return unavailable('NO_BROWSER_HOST')
    phase = 'DEPENDENCIES_UNAVAILABLE'
    try:
        if operation is None:
            from browser_local_motor import run_local_operation as operation
        if classify is None:
            from control_affordance import interface_hypothesis as classify
        phase = 'CONTEXT_UNAVAILABLE'
        ctx = host.call('active_context')
        if not isinstance(ctx, dict) or ctx.get('ok') is not True:
            return unavailable(phase)
        if ctx.get('scope') != 'INTERNAL_BROWSER' or ctx.get('status') != 'LOADED':
            return unavailable('NO_LOADED_INTERNAL_TAB')
        keys = ('tab_id', 'url', 'generation', 'scope', 'status')
        if any(k not in ctx or ctx[k] is None for k in keys):
            return unavailable('INCONCLUSIVE')
        expected = tuple(ctx[k] for k in keys)
        budget = SimpleNamespace(deadline_monotonic=time.monotonic()+1.5, cancellation_event=threading.Event(), check_active=lambda: None)
        phase = 'FIELD_PROBE_FAILED'
        probe = operation(host, ctx, 'field_probe', budget=budget)
        phase = 'REVALIDATION_UNAVAILABLE'
        live = host.call('active_context')
        if not isinstance(live, dict) or live.get('ok') is not True or tuple(live.get(k) for k in keys) != expected:
            return unavailable('TARGET_CHANGED')
        phase = 'CLASSIFICATION_FAILED'
        scene = classify(probe)
        if scene.get('status') != 'OBSERVED':
            return unavailable('PERCEPTION_INCOMPLETE')
        fields = []
        for field in scene.get('fields', [])[:32]:
            concept = field.get('concept')
            fields.append({'concept': concept if concept in _CONCEPTS else 'unknown',
                           'evidence': sorted({e for e in field.get('evidence', []) if isinstance(e, str) and e in _EVIDENCE})})
        kind = scene.get('kind')
        return {'status': 'OBSERVED_STRUCTURE', 'source': 'DOM_FIELD_PROBE',
                'interface': kind if kind in ('conversation_interface', 'interface_unclassified') else 'unknown',
                'fields': fields, 'field_count': len(fields), 'function_verified': False,
                'pixels_observed': False, 'action_executed': False}
    except Exception:
        return unavailable(phase)


def observe_browser_drawing(bridge):
    """Invoke the same read-only drawing path; only aggregate receipt leaves host."""
    from browser_context_read import draw_observed_browser
    from situated_web_intent import situation
    host=getattr(bridge,'_embedded_browser',None)
    try:
        ctx=situation(None,host,getattr(bridge,'_browser_scope_hint',None)=='EXTERNAL_REQUESTED')
        budget=SimpleNamespace(deadline_monotonic=time.monotonic()+5,cancellation_event=threading.Event(),check_active=lambda:None)
        r=draw_observed_browser(host,ctx,budget=budget)
        return {'status':r['status'],'receipt':r.get('observation_receipt',{}),'action_executed':False,
                'gui_render_verified':False,'pixels_observed':False}
    except Exception:
        return {'status':'UNAVAILABLE','action_executed':False,'pixels_observed':False}
