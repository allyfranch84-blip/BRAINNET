"""Live self-description from existing host evidence, without inference or actuation."""
import re
import unicodedata
from threading import Lock

_HISTORY_LOCK = Lock()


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
    browser = getattr(bridge, '_embedded_browser', None)
    from video_observation import current_signal
    video = {'status':'IDLE','audio':'NOT_OBSERVED'}
    if browser is not None:
        video, _ = _snapshot(lambda: current_signal(browser))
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
            'video': {'status': _status(video.get('status')), 'audio': _status(video.get('audio'))},
            'audio': {'reader': aus, 'status': _status(voice.get('state'))},
            'body': {'reader': bs, 'status': _status(body.get('status')),
                     'own_cursor_status': _status(own[0].get('status')) if len(own) == 1 else 'UNKNOWN',
                     'own_cursor_source': 'EXISTING_OWNERSHIP_REGISTRY' if len(own) == 1 else 'UNCONFIRMED'},
            'model_used': False, 'action_authorized': False, 'effect_verified': False,
            'consciousness_verified': False}


def _facts(state):
    facts = {k: state[k] for k in ('profile', 'configured_model', 'model_role',
                                    'automatic_model_selection')}
    for group in ('components', 'capabilities', 'vision', 'audio', 'body', 'video'):
        facts.update((group+'.'+k, v) for k, v in state[group].items())
    facts.update(('perception.'+k, v) for k, v in state['perception']['channels'].items())
    facts['perception.reader'] = state['perception']['reader']
    return facts


def revise(bridge, state, *, source='QUERY', outcome=None, visual=None, structural=None):
    """Compare runtime evidence, optionally using the existing durable H-MEM."""
    current = _facts(state)
    store=getattr(bridge,'_genisis_continuity',None)
    if store is not None:
        durable=store.observe(current,source=source,outcome=outcome,visual=visual,structural=structural)
        if durable is not None:return durable
    with _HISTORY_LOCK:
        previous, revision = getattr(bridge, '_genisis_self_previous', (None, 0))
        changes = [] if previous is None else [
            {'property': k, 'before': previous.get(k, 'UNKNOWN'), 'now': current.get(k, 'UNKNOWN')}
            for k in sorted(previous.keys() | current.keys()) if previous.get(k, 'UNKNOWN') != current.get(k, 'UNKNOWN')]
        revision += int(previous is None or bool(changes))
        bridge._genisis_self_previous = (current, revision)
    return {'revision': revision, 'baseline': previous is None, 'changes': changes,
            'scope': 'SESSION_IDENTITY_QUERIES', 'learning_verified': False,
            'persistence':'UNAVAILABLE' if store is not None else 'SESSION_ONLY'}


def report_history(bridge):
    store=getattr(bridge,'_genisis_continuity',None)
    state=store.summary() if store is not None else {'persistence':'SESSION_ONLY'}
    rows=store.history() if store is not None else []
    lines=['Histórico autobiográfico estrutural — '+state['persistence']+'.']
    if state['persistence']=='H_MEM_LOCAL':
        lines.append('Sessões: '+str(state['sessions'])+'; revisão: '+str(state['revision'])+
                     '; resultados de tarefas contabilizados: '+str(state['outcome_count'])+'.')
        for row in reversed(rows):
            changes='; '.join(c['property']+': '+str(c['before'])+' → '+str(c['now']) for c in row['changes'][:8])
            lines.append('Revisão '+str(row['revision'])+' ('+row['source']+'): '+(changes or 'estado inicial registrado')+'.')
        lines.append('Registros anteriores não provam o estado atual nem competência geral.')
    return {'status':'OBSERVED' if state['persistence']=='H_MEM_LOCAL' else 'UNAVAILABLE',
            'reply':'\n\n'.join(lines),'self_history':rows,'self_continuity':state,
            'semantic_learning_blocked':True,'logs':[],'dispatched':False,'goal_verified':False}

def report_identity(bridge, settings, text=None):
    s = discover(bridge, settings)
    history = revise(bridge, s)
    active = [k for k, v in s['components'].items() if v == 'INSTANTIATED']
    absent = [k for k, v in s['components'].items() if v == 'NOT_INSTANTIATED']
    lines = [f"Sou {s['host']}, um sistema cognitivo local no perfil {s['profile']}."]
    if s['configured_model'] == 'NOT_SELECTED':
        lines.append('Não confirmei qual modelo está configurado para linguagem.')
    else:
        lines.append(f"Para inferência textual, tenho {s['configured_model']} configurado; esse recurso não define minha identidade.")
        if s['model_role'] in ('EMBEDDING_ONLY', 'NO_COMPLETION'):
            lines.append('A configuração indica um modelo sem geração de texto.')
    if history.get('scope')=='PERSISTENT_HOST_METADATA':
        lines.append('Minha continuidade estrutural no H-MEM registra '+str(history['sessions'])+' sessões e revisão '+str(history['revision'])+'. Estados anteriores são históricos, não observações atuais. Use /identidade historico para consultar revisões preservadas.')
    if history['baseline']:
        lines.append('Esta é a primeira observação comparativa disponível.')
    elif history['changes']:
        changes = history['changes']
        lines.append('Desde a observação anterior, registrei mudanças: '+
                     '; '.join(f"{c['property']}: {c['before']} → {c['now']}" for c in changes[:8])+'.')
        if len(changes) > 8:
            lines.append(f"Outras {len(changes)-8} mudanças constam no recibo estruturado.")
    else:
        lines.append('Não observei mudanças nas propriedades consultadas desde a última observação.')
    if active:
        lines.append('Minha estrutura atual inclui '+', '.join(active)+'. Instanciação não comprova funcionamento.')
    if absent:
        lines.append('Ainda não estão instanciados: '+', '.join(absent)+'.')
    for label, key in (('Visão', 'vision'), ('Audição', 'audio')):
        item = s[key]
        lines.append(label+(': '+item['status']+'.' if item['reader'] == 'READ' else ': estado não confirmado.'))
    video=s['video']
    if video['status']!='IDLE':
        lines.append(f"Vídeo da aba ativa: amostra visual {video['status']}, áudio {video['audio']}. "
                     "Esses sinais não confirmam compreensão nem transcrição.")
    if s['body']['own_cursor_source'] == 'EXISTING_OWNERSHIP_REGISTRY':
        lines.append('Meu cursor lógico consta no registro de propriedade; estado '+s['body']['own_cursor_status']+'. Isso não comprova autoria causal.')
    else:
        lines.append('Não confirmei meu cursor no registro atual.')
    return {'status': 'OBSERVED' if getattr(bridge, '_kernel', None) is not None else 'UNAVAILABLE',
            'reply': '\n\n'.join(lines), 'self_discovery': s, 'self_revision': history,
            'semantic_learning_blocked': True, 'logs': [], 'dispatched': False, 'goal_verified': False,
            'local_conversation': {'skill': 'identity', 'model_used': False}}
