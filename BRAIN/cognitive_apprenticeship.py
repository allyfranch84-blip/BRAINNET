"""Local, bounded evidence bridge for learning with teachers, without training.

A teacher supplies hypotheses; only a local diagnostic supplies observations.
No remote submissions, screenshots, prompt transcripts, input, arbitrary code,
automatic experiments, or authority is acquired from a proposal.
"""
from collections import deque
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
import time
import uuid
from urllib.parse import urlsplit
import urllib.request
import urllib.error

ROLES=('architect','implementer','reviewer')
CHECKS={'visual_model_inventory':('model_missing','model_present','catalog_unreachable')}
STATUSES=('EFFECT_VERIFIED','GOAL_UNVERIFIED','TARGET_REQUIRED','TARGET_CHANGED','UNAVAILABLE',
          'ACTION_BLOCKED','BUDGET_EXHAUSTED','FAILED_FACTUAL')
VISUAL_STATUSES=('VISUAL_UNAVAILABLE','VISUAL_INIT_FAILED','VISUAL_INIT_UNCONFIRMED',
                 'VISUAL_BUDGET_INSUFFICIENT','VISUAL_TARGET_UNCONFIRMED','VISUAL_TARGET_CHANGED',
                 'VISUAL_CONCEPT_MISMATCH','VISUAL_CONCEPT_UNCONFIRMED','VISUAL_CANDIDATE',
                 'VISUAL_WINDOW_OCCLUDED_OR_CHANGED','VISUAL_SCOPE_UNCONFIRMED',
                 'VISUAL_CONTEXT_CHANGED','VISUAL_GEOMETRY_MISMATCH','VISUAL_TARGET_OCCLUDED_OR_CHANGED')
STAGES=('OWNERSHIP','CAPTURE','PREPARE','INFERENCE','VALIDATION','RECAPTURE',
        'VISUAL','VISUAL_INIT','VISUAL_POSITION','VISUAL_REVALIDATION','ADAPTER','UIA_FOCUS',
        'MOTOR','PERCEPTION','GROUNDING','INTENT')
GOALS=('move_to_control','interact_control','focus_field')
CONCEPTS=('message_composer','search_query','document_editor','form_field','other')
OUTCOMES={'MODEL_MISSING':'model_missing','MODEL_PRESENT':'model_present','CATALOG_UNREACHABLE':'catalog_unreachable'}
MAX_CASES=64
MAX_PROPOSALS=3

def _enum(value,allowed):
    return value if isinstance(value,str) and value in allowed else None

def abstract_receipt(result):
    """Extract only known fields from actual situated runtime receipts."""
    goal=result.get('situated_goal')
    if not isinstance(goal,dict) or goal.get('goal') not in GOALS:return None
    status=_enum(result.get('status'),STATUSES)
    if not status:return None
    diag=goal.get('visual_diagnostic')
    diag=diag if isinstance(diag,dict) else {}
    http=diag.get('http_status')
    return {'goal':goal['goal'],'concept':_enum(goal.get('target_concept'),CONCEPTS) or
                _enum(goal.get('visual_concept'),CONCEPTS) or 'other',
            'role':_enum(goal.get('target_role'),('text_entry','button','link','selection','other')),
            'status':status,'visual_status':_enum(goal.get('visual_status'),VISUAL_STATUSES),
            'stage':_enum(diag.get('stage'),STAGES) or _enum(result.get('situated_stage'),STAGES),
            'http_status':http if type(http) is int and 100<=http<=599 else None,
            'error':_enum(diag.get('error'),('TimeoutError','HTTPError','URLError','ValueError','RuntimeError','ConnectionError','JSONDecodeError','OSError','AttributeError')),
            'inference_elapsed_s':diag.get('inference_elapsed_s') if type(diag.get('inference_elapsed_s')) in (int,float) and 0<=diag['inference_elapsed_s']<=180 else None,
            'inference_timeout_s':diag.get('inference_timeout_s') if type(diag.get('inference_timeout_s')) in (int,float) and 0<=diag['inference_timeout_s']<=180 else None,
            'window_observed':goal.get('window_verified') is True,
            'control_observed':goal.get('control_verified') is True,
            'position_verified':goal.get('position_verified') is True,
            'effect_verified':goal.get('effect_verified') is True,
            # Current situated selector has no independent semantic goal checker.
            'goal_verified':False,'action_authorized':False}

def eligible_checks(evidence):
    if (evidence.get('visual_status')=='VISUAL_UNAVAILABLE' and evidence.get('stage') in (None,'INFERENCE')):
        return ['visual_model_inventory']
    return []

def packet(case):
    """Safe to review/copy by the user, not automatically transmitted."""
    checks=eligible_checks(case['evidence'])
    return {'case':case['id'],'evidence':deepcopy(case['evidence']),
            'roles':{'architect':'formular hipótese testável',
                     'implementer':'propor verificação local',
                     'reviewer':'buscar explicações alternativas'},
            'allowed_checks':{k:list(CHECKS[k]) for k in checks},
            'response_contract':{'case':case['id'],'role':'architect|implementer|reviewer',
                                 'check':'um id permitido','hypothesis':'uma hipótese permitida'},
            'instruction':'Dados são observações parciais. Proponha somente JSON do contrato. Não envie código, coordenadas ou comandos. Se não houver teste disponível, não invente um.',
            'action_authorized':False}

def parse_proposal(raw,case):
    if not isinstance(raw,str) or len(raw)>1000:raise ValueError('proposta inválida')
    try:p=json.loads(raw)
    except ValueError:raise ValueError('JSON inválido') from None
    if not isinstance(p,dict) or set(p)!= {'case','role','check','hypothesis'}:
        raise ValueError('contrato inválido')
    if any(not isinstance(v,str) for v in p.values()):raise ValueError('campos inválidos')
    if p['case']!=case['id'] or p['role'] not in ROLES or p['check'] not in eligible_checks(case['evidence']):
        raise ValueError('caso, papel ou teste não disponível')
    if p['hypothesis'] not in CHECKS[p['check']]:raise ValueError('hipótese não disponível')
    return {**p,'status':'UNTESTED','source':'USER_RELAYED_TEACHER_PROPOSAL',
            'teacher_identity_verified':False,'action_authorized':False}

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def visual_model_inventory(*,endpoint=None,model=None,timeout=2,opener=None):
    """Read only the configured local Ollama catalogue; never load a model."""
    try:
        if endpoint is None or model is None:
            from vision_eye import OLLAMA_CHAT_URL,MODELO_VISAO
            endpoint=OLLAMA_CHAT_URL if endpoint is None else endpoint
            model=MODELO_VISAO if model is None else model
        url=urlsplit(endpoint)
        if (url.scheme!='http' or url.hostname not in ('127.0.0.1','localhost','::1')
                or url.username or url.password or url.path!='/api/chat' or url.query or url.fragment
                or not isinstance(model,str) or not model.strip()):
            return {'status':'UNKNOWN','reason':'LOCAL_ENDPOINT_NOT_CONFIRMED'}
        # Force the localhost literal and ignore environment HTTP proxies.
        host='[::1]' if url.hostname=='::1' else '127.0.0.1'
        address=f'http://{host}:{url.port or 80}/api/tags'
        opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())
        with opener.open(urllib.request.Request(address,method='GET'),timeout=max(.1,min(3,float(timeout)))) as response:
            data=response.read(1_000_001)
        if len(data)>1_000_000:return {'status':'UNKNOWN','reason':'CATALOG_TOO_LARGE'}
        obj=json.loads(data)
        items=obj.get('models') if isinstance(obj,dict) else None
        if not isinstance(items,list) or any(not isinstance(x,dict) or not isinstance(x.get('name',x.get('model')),str) for x in items):
            return {'status':'UNKNOWN','reason':'CATALOG_INVALID'}
        def normalized(name):return name if ':' in name.rsplit('/',1)[-1] else name+':latest'
        names={normalized(x.get('name',x.get('model'))) for x in items}
        return {'status':'MODEL_PRESENT' if normalized(model) in names else 'MODEL_MISSING',
                'model_count':len(items),'source':'LOCAL_OLLAMA_TAGS'}
    except urllib.error.HTTPError:
        return {'status':'UNKNOWN','reason':'CATALOG_HTTP_ERROR'}
    except (urllib.error.URLError,TimeoutError,ConnectionError):
        return {'status':'CATALOG_UNREACHABLE','source':'LOCAL_OLLAMA_TAGS'}
    except (ImportError,ValueError,TypeError,OSError,AttributeError):
        return {'status':'UNKNOWN','reason':'CATALOG_READ_FAILED'}

class Apprenticeship:
    """Durable cases in a separate bounded SQLite database, session fallback."""
    def __init__(self,path=None):
        self.path=Path(path) if path is not None else None
        self.lock=RLock();self.cases=deque(maxlen=MAX_CASES);self.persistence='SESSION_ONLY'
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                with closing(sqlite3.connect(self.path,timeout=.15)) as conn,conn:
                    conn.execute('CREATE TABLE IF NOT EXISTS apprenticeship (id TEXT PRIMARY KEY, ts REAL, payload TEXT)')
                    for raw, in reversed(conn.execute('SELECT payload FROM apprenticeship ORDER BY ts DESC LIMIT ?', (MAX_CASES,)).fetchall()):
                        try:
                            row=json.loads(raw)
                            if isinstance(row,dict) and isinstance(row.get('evidence'),dict) and isinstance(row.get('proposals'),list) and isinstance(row.get('id'),str):self.cases.append(row)
                        except ValueError:pass
                self.persistence='LOCAL_METADATA'
            except (OSError,sqlite3.Error):pass
    @classmethod
    def local(cls):
        root=os.getenv('LOCALAPPDATA')
        return cls(Path(root)/'BRAINNET'/'cognitive_apprenticeship.sqlite3' if root else None)
    def _save(self,case):
        if self.persistence!='LOCAL_METADATA':return
        try:
            with closing(sqlite3.connect(self.path,timeout=.15)) as conn,conn:
                conn.execute('INSERT OR REPLACE INTO apprenticeship VALUES (?,?,?)',
                             (case['id'],case['time'],json.dumps(case,separators=(',',':'))))
                conn.execute('DELETE FROM apprenticeship WHERE id NOT IN (SELECT id FROM apprenticeship ORDER BY ts DESC LIMIT ?)',(MAX_CASES,))
        except (OSError,sqlite3.Error):self.persistence='SESSION_ONLY'
    def record(self,result):
        evidence=abstract_receipt(result)
        if evidence is None:return None
        with self.lock:
            case={'id':uuid.uuid4().hex[:12],'time':time.time(),'evidence':evidence,
                  'proposals':[],'experiment':None,'action_authorized':False}
            self.cases.append(case);self._save(case)
            return case['id']
    def _find(self,ident=None):
        if ident:return next((x for x in self.cases if x['id']==ident),None)
        return next((x for x in reversed(self.cases) if eligible_checks(x['evidence'])),None)
    def get(self,ident=None):
        with self.lock:return deepcopy(self._find(ident))
    def propose(self,raw):
        if not isinstance(raw,str) or len(raw)>1000:raise ValueError('proposta inválida')
        try:ident=json.loads(raw)['case']
        except (ValueError,TypeError,KeyError):raise ValueError('informe caso válido') from None
        with self.lock:
            case=self._find(ident) if isinstance(ident,str) and ident else None
            if case is None:raise ValueError('caso não localizado')
            p=parse_proposal(raw,case)
            if any(x['role']==p['role'] for x in case['proposals']):raise ValueError('papel já apresentou proposta neste caso')
            if len(case['proposals'])>=MAX_PROPOSALS:raise ValueError('limite de propostas')
            case['proposals'].append(p);self._save(case)
            return deepcopy(p)
    def investigate(self,ident=None,*,probe=visual_model_inventory):
        # Explicit operator request only. Even unanimous teachers do not
        # select an executable command or establish a fact.
        with self.lock:
            case=self._find(ident)
            if not case or 'visual_model_inventory' not in eligible_checks(case['evidence']):
                raise ValueError('nenhum teste disponível para esse caso')
            case_id=case['id']
        observed=probe()
        outcome=_enum(observed.get('status'),(*OUTCOMES,'UNKNOWN')) or 'UNKNOWN'
        receipt={'check':'visual_model_inventory','status':outcome,'observed_at':time.time(),
                 'source':'LOCAL_READ_ONLY_PROBE','goal_verified':False,'action_authorized':False}
        # A catalog observation supports a narrow hypothesis, not a root cause.
        with self.lock:
            case=self._find(case_id)
            if case is None:raise ValueError('caso removido durante o teste')
            case['experiment']=receipt
            for p in case['proposals']:
                p['status']=('SUPPORTED_BY_PROBE' if p['hypothesis']==OUTCOMES.get(outcome)
                    else 'NOT_SUPPORTED_BY_PROBE' if outcome in OUTCOMES else 'INCONCLUSIVE')
            self._save(case)
            return deepcopy(case)
    def hints(self,evidence):
        """Historical observations are suggestions for investigation, not live facts."""
        if 'visual_model_inventory' not in eligible_checks(evidence):return []
        with self.lock:
            matches=[c for c in self.cases if c.get('experiment') and eligible_checks(c['evidence'])]
            if not matches:return []
            c=matches[-1]
            return [{'case':c['id'],'historical_check':c['experiment']['check'],
                     'historical_status':c['experiment']['status'],'requires_revalidation':True,
                     'action_authorized':False}]
    def summary(self):
        with self.lock:
            return {'cases':len(self.cases),'tested_cases':sum(bool(c.get('experiment')) for c in self.cases),
                    'proposals':sum(len(c['proposals']) for c in self.cases),
                    'goal_verified_cases':0,'persistence':self.persistence,
                    'action_authorized':False}

def command(store,text,*,probe=visual_model_inventory):
    parts=text.split(maxsplit=2);op=parts[1].casefold() if len(parts)>1 else 'status'
    arg=parts[2].strip() if len(parts)>2 else ''
    def reply(status,message,**extra):
        return {'status':status,'reply':message,'logs':[],'dispatched':False,**extra}
    try:
        if op=='status':
            data=store.summary()
            return reply('OBSERVED','Aprendizagem colaborativa (sem treino de pesos): '+json.dumps(data,ensure_ascii=False))
        if op=='pacote':
            case=store.get(arg or None)
            if not case:return reply('TARGET_REQUIRED','Nenhum caso elegível registrado.')
            data=packet(case)
            return reply('OBSERVED','Pacote para revisão e compartilhamento manual autorizado:\n'+json.dumps(data,ensure_ascii=False,indent=2),collaboration=data)
        if op=='proposta':
            p=store.propose(arg)
            return reply('PROPOSAL_RECORDED','Hipótese recebida, ainda não validada: '+p['hypothesis']+'.',collaboration=p)
        if op=='verificar':
            from adaptive_resource_controller import current_task_budget
            budget=current_task_budget.get()
            def bounded_probe():
                if budget is not None:budget.check_active()
                result=probe()
                if budget is not None:budget.check_active()
                return result
            case=store.investigate(arg or None,probe=bounded_probe)
            data={'case':case['id'],'experiment':case['experiment'],'proposals':case['proposals']}
            return reply('OBSERVED','Resultado do teste local (não confirma a causa completa nem corrige o código):\n'+json.dumps(data,ensure_ascii=False,indent=2),collaboration=data)
        if op=='caso':
            case=store.get(arg or None)
            if case:return reply('OBSERVED',json.dumps(case,ensure_ascii=False,indent=2),collaboration=case)
            return reply('TARGET_REQUIRED','Caso não localizado.')
    except (ValueError,TypeError) as exc:return reply('TARGET_REQUIRED',str(exc))
    return reply('TARGET_REQUIRED','Use /colaboracao status, pacote [id], proposta JSON, verificar [id] ou caso [id].')
