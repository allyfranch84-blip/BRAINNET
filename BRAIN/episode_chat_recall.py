"""Explicit scoped episode recall from the existing chat command path."""
from contextlib import closing, nullcontext
from pathlib import Path
import sqlite3
import os
import json
from time import monotonic

ROLES = frozenset(('subject', 'object', 'subject_label', 'object_label'))
USAGE = 'Use /memoria reconstruir porta ou /memoria reconstruir subject=porta :: object=eixo.'


def parse_cues(argument):
    if not isinstance(argument, str) or len(argument) > 1100:
        raise ValueError('INVALID_CUES')
    cues = []
    for part in argument.split('::'):
        role, sep, value = part.strip().partition('=')
        if not sep:
            role, value = 'subject_label', role
        role, value = role.strip().lower(), value.strip()
        if role not in ROLES or not 1 <= len(value) <= 256 or any(ord(c) < 32 for c in value):
            raise ValueError('INVALID_CUE')
        cues.append((role, value))
    if not 1 <= len(cues) <= 4:
        raise ValueError('INVALID_CUES')
    return cues


class ScopedEpisodeReader:
    """Read only the selected scope and metadata; never load raw episode payloads."""
    def __init__(self, path, scope):
        from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE
        if not isinstance(scope, str) or not 1 <= len(scope) <= 80 or scope == PUBLIC_SCOPE:
            raise ValueError('INVALID_SCOPE')
        self.scope = scope
        self.path = Path(path)
        self.index = ConceptualIndex(self.path, read_only=True)

    def get_episodic_node(self, episode_id):
        if not isinstance(episode_id, str) or not 1 <= len(episode_id) <= 128:
            raise ValueError('INVALID_EPISODE')
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.5)) as con:
            con.execute('PRAGMA query_only=ON')
            row = con.execute('SELECT node_id,session_id,context_tuple FROM hmem_nodes WHERE node_id=? AND session_id=?',
                              (episode_id,self.scope)).fetchone()
        return {'node_id':row[0],'session_id':row[1],'context':row[2]} if row else None

    def read_reconstruction_record(self, episode_id):
        """Only selected controlled-scene descriptors, bounded at the SQL boundary."""
        if not isinstance(episode_id,str) or not 1<=len(episode_id)<=128:
            raise ValueError('INVALID_EPISODE')
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as con:
            con.execute('PRAGMA query_only=ON')
            row=con.execute("""SELECT node_id,session_id,context_tuple,timestamp,step_idx,
                CASE WHEN context_tuple='moac-contours-1' THEN length(CAST(payload_json AS BLOB)) END,
                CASE WHEN context_tuple='moac-contours-1' AND length(CAST(payload_json AS BLOB))<=262144
                     THEN payload_json END
                FROM hmem_nodes WHERE node_id=? AND session_id=?""",(episode_id,self.scope)).fetchone()
        if row is None:
            return None
        node=dict(node_id=row[0],session_id=row[1],context=row[2],timestamp=row[3],step_idx=row[4],
                  payload_status='UNAVAILABLE')
        if row[2]=='moac-contours-1':
            if row[5] is None or row[5]>262144:
                node['payload_status']='PAYLOAD_LIMIT'
            else:
                try:
                    node['payload']=json.loads(row[6]); node['payload_status']='AVAILABLE'
                except (TypeError,ValueError,RecursionError):
                    node['payload_status']='INVALID_STORED_SCENE'
        return node

    def read_episode_positions(self, episode_id, timestamp):
        """Return only bounded metadata from the selected conversation."""
        from wave_episode_timeline import WINDOW_SECONDS, MAX_RECORDS, stored_time
        if not isinstance(episode_id,str) or not 1<=len(episode_id)<=128 or not stored_time(timestamp):
            raise ValueError('INVALID_EPISODE_POSITION')
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as con:
            con.execute('PRAGMA query_only=ON')
            # Bound VM work as well as result count; this is not a hard I/O deadline.
            remaining=1000
            def progress():
                nonlocal remaining
                remaining-=1
                return remaining<=0
            con.set_progress_handler(progress,1000)
            return con.execute("""SELECT node_id,timestamp,step_idx FROM hmem_nodes
                WHERE session_id=? AND timestamp BETWEEN ? AND ?
                AND EXISTS (SELECT 1 FROM hmem_nodes WHERE node_id=? AND session_id=? AND timestamp=?)
                ORDER BY timestamp,node_id LIMIT ?""",(self.scope,timestamp-WINDOW_SECONDS,
                timestamp+WINDOW_SECONDS,episode_id,self.scope,timestamp,MAX_RECORDS+1)).fetchall()

    def recall_concept(self, scope, value, *, role, limit=8, source_kind=None):
        if scope != self.scope:
            raise ValueError('SCOPE_MISMATCH')
        return self.index.recall_evidenced(scope,value,role=role,limit=limit,source_kind=source_kind)

    def recall_episode_concepts(self, scope, value, *, role, limit=8):
        receipt = self.recall_concept(scope,value,role=role,limit=limit,source_kind='document')
        rows = []
        for row in receipt['candidates']:
            ep = row['roles'].get('episode')
            if not isinstance(ep,str) or row['reference'] != 'episode:'+ep:
                continue
            if not self.get_episodic_node(ep):
                raise ValueError('EPISODE_UNAVAILABLE')
            rows.append(row)
        return {**receipt,'candidates':rows,'status':'TRUNCATED' if receipt['truncated'] else 'CANDIDATES' if rows else 'NO_MATCH'}


def _reply(status, text):
    return {'status':status,'reply':text,'logs':[],'dispatched':False}


def reconstruct_chat(host, argument, *, default_path, scope_available, integrated=False):
    """Existing lifecycle lock guards chat scope, including deletion and switching."""
    try:
        cues = parse_cues(argument)
    except ValueError:
        return _reply('TARGET_REQUIRED',USAGE)
    kernel = host._kernel
    lock = getattr(kernel,'_runtime_task_lock',None)
    scope = getattr(host,'_active_workspace_chat',None)
    if not isinstance(scope,str) or not scope:
        return _reply('TARGET_REQUIRED','Selecione uma conversa ativa antes de recuperar um episódio.')
    from adaptive_resource_controller import current_task_budget, BudgetExhausted
    budget = current_task_budget.get()

    def check():
        if current_task_budget.get() is not budget:
            raise ValueError('TASK_CONTEXT_CHANGED')
        if budget is not None:
            budget.check_active()
        if getattr(host,'_active_workspace_chat',None) != scope or not scope_available(scope):
            raise ValueError('CHAT_SCOPE_CHANGED')
        if budget is not None:
            budget.check_active()

    def budget_failure():
        return _reply('BUDGET_EXHAUSTED','Recuperação cancelada ou prazo atingido. Nenhuma evidência recuperada foi entregue.')

    def deliver(response):
        # Revalidate after realization as well as after the database read.
        # Host/UI delivery still requires its own scoped lifecycle checks.
        try:
            with lock if lock is not None else nullcontext():
                check()
                return response
        except BudgetExhausted:
            return budget_failure()
        except Exception:
            return _reply('UNAVAILABLE','Escopo da conversa ou tarefa indisponível.')

    read_started=None
    read_status='UNAVAILABLE'
    try:
        with lock if lock is not None else nullcontext():
            check()
            memory = getattr(kernel,'_kiwix_hmem',None)
            path = Path(memory.db_path if memory is not None else default_path)
            if not path.is_file():
                return _reply('UNAVAILABLE','Memória episódica indisponível; nenhum banco foi criado.')
            from shared_episode_recall import recall_shared_episode
            expand_labels = os.getenv('BRAINNET_WAVES_SUPRAMODAL_RECALL') == '1'
            read_started=monotonic()
            reader=ScopedEpisodeReader(path,scope)
            result = recall_shared_episode(reader,scope,cues,limit=8,
                                           expand_label_anchors=expand_labels)
            check()
            reconstruction=None
            # The explicit host reconstruction command requests the existing
            # multimodal read path as a whole. Direct laboratory callers keep
            # their prior opt-in defaults. Explicit 0 still disables each view.
            default='1' if integrated is True else '0'
            if os.getenv('BRAINNET_WAVES_MULTIMODAL_RECALL',default)=='1' and result['status']=='RECALLED_PROPOSALS':
                from wave_multimodal_recall import reconstruct_views
                reconstruction=reconstruct_views(reader,result['episode'],scope,
                    render_outline=os.getenv('BRAINNET_WAVES_MEMORY_OUTLINE')=='1',
                    include_timeline=os.getenv('BRAINNET_WAVES_EPISODE_TIMELINE',default)=='1',
                    include_acquisitions=os.getenv('BRAINNET_WAVES_AV_MEMORY',default)=='1')
            check()
            read_status={'RECALLED_PROPOSALS':'OBSERVED','NO_MATCH':'EMPTY',
                         'AMBIGUOUS':'PARTIAL','SEARCH_INCOMPLETE':'PARTIAL'}.get(result['status'],'UNAVAILABLE')
            if reconstruction is not None and reconstruction['status']=='UNAVAILABLE':
                read_status='PARTIAL'
    except BudgetExhausted:
        read_status='CANCELLED'
        return budget_failure()
    except Exception:
        return _reply('UNAVAILABLE','Não foi possível recuperar evidências consistentes da conversa ativa.')
    finally:
        if read_started is not None:
            # Host read/reconstruction envelope only, not sensory acquisition,
            # facts, or confirmation that the GUI delivered the response.
            try:
                from temporal_evidence import publish_temporal
                publish_temporal(kernel,'hmem_recall',read_status,read_started,monotonic())
            except Exception:
                pass
    status=result['status']
    if status != 'RECALLED_PROPOSALS':
        messages={'AMBIGUOUS':'Mais de um episódio corresponde às pistas. Acrescente outra pista.',
                  'NO_MATCH':'Nenhum episódio indexado corresponde às pistas desta conversa.',
                  'SEARCH_INCOMPLETE':'A busca atingiu o limite de evidências; refine as pistas.'}
        return deliver(_reply(status,messages.get(status,'Recuperação inconclusiva.')))
    ep=result['episode']; related=result['related']
    lines=['Episódio recuperado da conversa ativa; excertos e relações são registros/propostas, não fatos verificados.']
    if ep['multimodal']['conceptual']['status']=='CONFLICTING_PROPOSALS':
        lines.append('Atenção: há propostas conceituais conflitantes neste episódio.')
    for row in ep['semantic']:
        excerpt=row['text'][:400]
        lines.append('Trecho armazenado: '+excerpt+(' [limitado]' if len(row['text'])>400 else ''))
        lines.append('Referência da unidade: '+row['unit_id'])
    lines.append('Propostas relacionadas no MOAC: '+related['status']+' ('+str(len(related['references']))+').')
    if 'supramodal' in result:
        transfer = result['supramodal']
        lines.append('Associação contextual de rótulos: '+transfer['status']+'. Identidade não verificada.')
        if transfer['derived_anchors'] and related['status']=='CANDIDATES':
            for row in related['references']:
                lines.append('Unidade conceitual relacionada (proposta): '+row['unit_id'])
    if reconstruction is None:
        lines.append('Visual: não solicitado. Áudio: não reconstruído. Procedimentos: não solicitados. Nenhuma ação executada.')
        return deliver(_reply(status,'\n'.join(lines)))
    lines.append('Reconstrução multimodal: '+reconstruction['status']+'.')
    outline=reconstruction.pop('outline',None)
    if outline is not None:
        lines.append('Visual: contornos reconstruídos preparados para o chat; sem pixels ou cores originais. A prévia pode ser arquivada nesta conversa.')
    else:
        lines.append('Visual: '+reconstruction['visual']['status']+'; imagem não exibida.')
    temporal=reconstruction['temporal']
    if temporal['status']=='STORED_EPISODE_POSITION':
        lines.append('Posição episódica armazenada: passo '+str(temporal['step_index'])+'; sequência sensorial não reconstruída.')
    else:
        lines.append('Posição episódica indisponível.')
    timeline=reconstruction.get('timeline')
    if timeline is not None:
        lines.append('Vizinhança cronológica de registros: '+timeline['status']+'. Não comprova sequência sensorial nem mesma experiência.')
        for group in timeline['records']:
            steps=', '.join(str(e['step_index'])+(' (episódio selecionado)' if e['selected'] else '') for e in group['entries'])
            lines.append(f"Horário relativo ao registro selecionado: {group['offset_seconds']:+.3f} s; passos {steps}.")
    acquisitions=reconstruction.get('acquisitions')
    if acquisitions is not None:
        lines.append('Métricas de aquisição vinculadas: '+acquisitions['status']+' ('+str(len(acquisitions['records']))+'). Sem áudio bruto, pixels ou sincronização verificada.')
        if acquisitions['status']=='STORED_ACQUISITIONS':
            paired=sum(len(record['events'])==2 for record in acquisitions['records'])
            partial=len(acquisitions['records'])-paired
            lines.append(f'Amostras vinculadas: {paired} pares sequenciais, {partial} somente visuais; áudio do mix do sistema, não atribuído à janela.')
    lines.append('Áudio: não reconstruído. Modalidades são proveniência de propostas. Nenhuma ação executada.')
    return deliver({**_reply(status,'\n'.join(lines)), 'reconstruction':reconstruction,
                    **({'visual':outline} if outline is not None else {})})
