"""Live self-description from existing host evidence, without inference or actuation."""
import re
import unicodedata


_COMPONENTS = (
    ('contexto', 'context_engine'), ('hiperdimensão', 'vsa'),
    ('presente perceptivo', 'perceptual_present'), ('visão', 'vision'),
    ('atenção visual', 'visual_attention'), ('interface', 'eye'),
    ('atuador', 'effector'), ('memória procedural', 'pdag'),
    ('memória situada', 'situation_memory'), ('córtex conceitual', 'concept_cortex'),
    ('metacognição', 'metacognition'), ('verificador', 'verifier'),
)
_STATUS = frozenset(('OBSERVED', 'PARTIAL', 'STALE', 'UNAVAILABLE', 'CONTEXT_CHANGED',
                     'IDLE', 'STARTING', 'SAMPLING', 'RUNNING', 'STOPPED', 'COMPLETED',
                     'TARGET_CHANGED', 'CAPTURE_UNAVAILABLE', 'AUTHORIZATION_REQUIRED',
                     'LISTENING', 'ERROR', 'FAILED', 'CANCELLED', 'BUSY', 'DISABLED',
                     'NOT_OBSERVED', 'LAST_OBSERVED', 'GEOMETRY_CHANGED', 'TOPOLOGY_UNCONFIRMED',
                     'ACTIVE', 'INACTIVE', 'BASELINE', 'CHANGED', 'STABLE'))


def identity_query(text):
    if not isinstance(text, str) or len(text) > 120:
        return False
    s = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                if not unicodedata.combining(c))
    s = ' '.join(s.split()).rstrip('?.!').strip()
    return s == '/identidade' or bool(re.fullmatch(
        r'(?:quem e voce|quem voce e|que e voce|o que voce e|o que e voce|'
        r'qual (?:e )?(?:o )?seu nome|como voce se chama|voce e (?:um )?llm|'
        r'voce e (?:um )?modelo de linguagem|qual (?:e )?sua identidade)', s))


def _snapshot(reader):
    if not callable(reader):
        return {}, 'NOT_INITIALIZED'
    try:
        row = reader()
    except Exception:
        return {}, 'UNAVAILABLE'
    return (row, 'READ') if isinstance(row, dict) else ({}, 'UNAVAILABLE')


def _status(value):
    return value if isinstance(value, str) and value in _STATUS else 'UNKNOWN'


def discover(bridge, settings):
    """Read only already-instantiated providers. No lazy init or self-certification."""
    from operational_self import operational_state
    kernel = getattr(bridge, '_kernel', None)
    settings = settings if isinstance(settings, dict) else {}
    base = operational_state(bridge, settings.get('model'))
    components = {label: 'INSTANTIATED' if getattr(kernel, attr, None) is not None
                  else 'NOT_INSTANTIATED' for label, attr in _COMPONENTS}
    present, ps = _snapshot(getattr(getattr(kernel, 'perceptual_present', None), 'snapshot', None))
    channels = present.get('channels', {})
    if not isinstance(channels, dict):
        channels = {}
    perception = {k: _status(channels[k].get('status'))
                  for k in ('spatial', 'windows', 'uia') if isinstance(channels.get(k), dict)}
    vision, vs = _snapshot(getattr(bridge, 'get_genesis_status', None))
    voice, aus = _snapshot(getattr(getattr(bridge, '_ear', None), 'status', None))
    body, bs = _snapshot(getattr(getattr(bridge, '_global_proprioception', None), 'snapshot', None))
    cursors = body.get('cursors', [])
    own = [c for c in cursors if isinstance(c, dict) and c.get('id') == 'agent_0'
           and c.get('owner') == 'BRAINNET' and c.get('control') == 'OWNED_LOGICAL'] if isinstance(cursors, list) else []
    return {'schema': 'brainnet.self.discovery.v1', 'host': base['host'], 'profile': base['profile'],
            'configured_model': base['model'], 'model_role': base['model_role'],
            'automatic_model_selection': settings.get('automatic') is True,
            'components': components, 'capabilities': {k: v['status'] for k, v in base['capabilities'].items()},
            'perception': {'reader': ps, 'channels': perception},
            'vision': {'reader': vs, 'status': _status(vision.get('status'))},
            'audio': {'reader': aus, 'status': _status(voice.get('state'))},
            'body': {'reader': bs, 'status': _status(body.get('status')),
                     'own_cursor_status': _status(own[0].get('status')) if len(own) == 1 else 'UNKNOWN',
                     'own_cursor_source': 'EXISTING_OWNERSHIP_REGISTRY' if len(own) == 1 else 'UNCONFIRMED'},
            'model_used': False, 'action_authorized': False, 'effect_verified': False,
            'consciousness_verified': False}


def report_identity(bridge, settings):
    s = discover(bridge, settings)
    present = ', '.join(k for k, v in s['components'].items() if v == 'INSTANTIATED') or 'nenhum confirmado'
    absent = ', '.join(k for k, v in s['components'].items() if v == 'NOT_INSTANTIATED') or 'nenhum nesta lista'
    lines = [f"Sou a interface do sistema local {s['host']}, no perfil {s['profile']}.",
             f"O modelo de linguagem configurado é {s['configured_model']}; ele é um recurso de inferência do sistema, não o sistema inteiro.",
             'Componentes atualmente instanciados: '+present+'.',
             'Componentes não instanciados nesta consulta: '+absent+'.',
             'Estado dos sentidos: visão '+s['vision']['status']+'; audição '+s['audio']['status']+'.',
             'Cursor próprio: '+s['body']['own_cursor_status']+' (registro de propriedade lógica, não autoria causal comprovada).',
             'Instanciação não prova competência. Esta descrição foi consultada no sistema, sem chamar o modelo de linguagem.']
    return {'status': 'OBSERVED', 'reply': '\n\n'.join(lines), 'self_discovery': s,
            'semantic_learning_blocked': True, 'logs': [], 'dispatched': False, 'goal_verified': False,
            'local_conversation': {'skill': 'identity', 'model_used': False}}
