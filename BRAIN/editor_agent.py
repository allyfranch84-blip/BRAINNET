"""Bounded local project drafts for the existing editor. Never executes code."""
import ast
import hashlib
import json
import re
import copy
import threading
import unicodedata
import uuid
from pathlib import Path

from neural_specialist import coding_hint


def project_kind(text):
    """Detect a creation goal, not an application to open or a site to visit.
    Existing-file changes stay on the existing scoped editor path.
    """
    if not isinstance(text,str) or not 1<=len(text)<=3000:return None
    s=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
    words=''.join(c if c.isalnum() else ' ' for c in s).split()
    if not words or words[0] not in {'faca','faz','crie','criar','implemente','escreva','desenvolva','construa','monte','gere'}:return None
    if set(words)&{'existente','existentes','apague','substitua','modifique','corrija','refatore'}:return None
    # Classify the artifact itself rather than any mention of "site".
    lead=' '.join(words[1:9])
    if re.match(r'(?:(?:um|uma|o|a) )?(?:site|website|pagina web|landing page|loja virtual|loja online|e commerce|aplicativo web|app web|sistema web)\b',lead):
        return 'WEB_STATIC'
    if (coding_hint(text) and 'python' in words and not set(words)&{'arquivo','arquivos','navegador','terminal','execute','executar'}):
        return 'PYTHON'
    # Clear new program requests need not spell out a language. Python is a
    # local draft assumption, not an obligation to overwrite or run anything.
    if re.match(r'(?:(?:um|uma) )?(?:programa|script|calculadora|algoritmo|aplicativo desktop)\b', lead) and not set(words)&{'arquivo','arquivos','navegador','terminal','execute','executar','javascript','typescript','java','rust','sql','android','ios'}:
        return 'PYTHON'
    return None

def implementation_request(text):
    return project_kind(text) is not None

def project_resume_request(text):
    if not isinstance(text,str):return False
    q=' '.join(text.casefold().strip().rstrip('.!').split())
    return q in ('continue o projeto','continuar o projeto','retome o projeto','retomar o projeto','continue projeto','continue a criação do projeto','continue a criacao do projeto')

class ProjectDraftStore:
    """One bounded, isolated draft and generation lease per user chat."""
    def __init__(self,limit=12):
        self.lock=threading.RLock()
        self.limit=limit
        self.drafts={}
        self.running=set()

    def begin(self,scope,question,*,resume=False):
        with self.lock:
            if scope in self.running:return 'BUSY',None
            prior=self.drafts.get(scope)
            if resume:
                if prior is None:return 'MISSING',None
                if prior.get('ready',False):return 'READY',copy.deepcopy(prior)
            elif prior is not None:
                if prior.get('ready',False) or prior.get('plan',{}).get('objective')!=question:
                    return 'PENDING',copy.deepcopy(prior)
            if prior is None and len(set(self.drafts)|self.running)>=self.limit:return 'FULL',None
            self.running.add(scope)
            return 'RUN',copy.deepcopy(prior)

    def save(self,scope,draft):
        with self.lock:
            if scope not in self.running:raise ValueError('PROJECT_LEASE_LOST')
            self.drafts[scope]=copy.deepcopy(draft)

    def end(self,scope):
        with self.lock:self.running.discard(scope)

    def peek(self,scope):
        with self.lock:return copy.deepcopy(self.drafts.get(scope))

    def discard(self,scope,ident):
        with self.lock:
            if scope in self.running:raise ValueError('KERNEL_BUSY')
            current=self.drafts.get(scope)
            if current is None or current.get('id')!=ident:raise ValueError('DRAFT_NOT_FOUND')
            self.drafts.pop(scope)

def plan_schema():
    return {'type':'object','additionalProperties':False,'required':['goal','requirements','acceptance','assumptions'],
            'properties':{'goal':{'type':'string','maxLength':180},
                **{key:{'type':'array','minItems':0 if key=='assumptions' else 2,'maxItems':5,
                         'items':{'type':'string','minLength':3,'maxLength':140}}
                   for key in ('requirements','acceptance','assumptions')}}}

def normalize_plan(question,kind,raw=None):
    """Translate a proposed goal into the supported, bounded file DAG.
    Model text cannot add a tool, permission, arbitrary filename, or side effect.
    """
    if kind not in ('PYTHON','WEB_STATIC'):raise ValueError('PROJECT_KIND')
    sales=kind=='WEB_STATIC' and bool(re.search(r'\b(?:vend\w*|loja|compr\w*|produt\w*|commerce|comercio)\b',question.casefold()))
    base_requirements=(['Catálogo de produtos de exemplo','Carrinho e total local','Interface responsiva','Sem pagamento real ou dados pessoais'] if sales else
                       ['Interface web responsiva','Navegação e conteúdo local','Interações locais, sem coleta de dados'] if kind=='WEB_STATIC' else
                       ['Implementar o comportamento solicitado','Tratar entradas e limites','Testes independentes'])
    checks=(['index.html referencia styles.css e app.js locais','Controles de catálogo e carrinho presentes','JavaScript verificado sintaticamente quando Node estiver disponível'] if sales else
            ['Estrutura HTML e referências locais consistentes','CSS e JavaScript separados','Nenhuma publicação ou execução automática'] if kind=='WEB_STATIC' else
            ['Código Python sintaticamente válido','Testes importam solution e contêm assertivas','Nenhum teste executado automaticamente'])
    assumed=(['Protótipo local com dados fictícios; não integra pagamentos, hospedagem nem servidor'] if sales else
             ['Projeto web estático local, sem backend ou publicação'] if kind=='WEB_STATIC' else
             ['Projeto Python independente no editor, sem executar código'])
    source='CAPABILITY_PROFILE'
    try:
        def unique(pairs):
            value={}
            for key,item in pairs:
                if key in value:raise ValueError('DUPLICATE_PLAN_FIELD')
                value[key]=item
            return value
        value=json.loads(raw,object_pairs_hook=unique) if isinstance(raw,str) and len(raw)<=4096 else None
        if (isinstance(value,dict) and set(value)=={'goal','requirements','acceptance','assumptions'}
                and isinstance(value['goal'],str) and 3<=len(value['goal'].strip())<=180
                and all(isinstance(value[k],list) and (0 if k=='assumptions' else 2)<=len(value[k])<=5
                        and all(isinstance(x,str) and 3<=len(x.strip())<=140 for x in value[k]) for k in ('requirements','acceptance','assumptions'))):
            # Only descriptive requirements, no generated actions. Original
            # question is always authoritative, followed by these hypotheses.
            base_requirements+=value['requirements']
            checks+=value['acceptance'];assumed+=value['assumptions']
            source='MODEL_PROPOSAL_WITH_CAPABILITY_CONSTRAINTS'
    except (ValueError,TypeError):pass
    files=('index.html','styles.css','app.js') if kind=='WEB_STATIC' else ('solution.py','test_solution.py')
    stages=[{'id':'PLAN','goal':'Definir objetivo, requisitos, premissas e critérios','depends_on':[],'status':'READY'}]
    for index,file in enumerate(files):
        step='FILE_'+str(index+1)
        stages.append({'id':step,'goal':'Gerar '+file,'file':file,
                       'depends_on':['PLAN'] if index==0 else ['PLAN','FILE_1'],'status':'PENDING'})
    stages.append({'id':'VALIDATE','goal':'Verificar os arquivos e suas relações sem executá-los','depends_on':[s['id'] for s in stages[1:]],'status':'PENDING'})
    return {'kind':kind,'objective':question,'profile':'STORE_FRONT' if sales else kind,'source':source,
            'requirements':list(dict.fromkeys(base_requirements))[:9],
            'acceptance':list(dict.fromkeys(checks))[:9],'assumptions':list(dict.fromkeys(assumed))[:6],
            'stages':stages,'files':list(files),'action_authorized':False}


def schema():
    return {'type': 'object', 'properties': {
        'module': {'type': 'string', 'maxLength': 12000},
        'tests': {'type': 'string', 'maxLength': 12000}},
        'required': ['module', 'tests'], 'additionalProperties': False}


def prompt(question):
    return ('Produza um projeto Python novo e independente, sem modificar arquivos existentes. '
            'Retorne JSON com module (codigo completo de solution.py) e tests (codigo completo de test_solution.py). '
            'Os testes devem importar de solution e usar unittest ou pytest, com asserts reais; '
            'inclua casos normais, limites e requisitos do pedido. Use biblioteca padrao quando possivel. '
            'Nao execute codigo, nao alegue testes executados, nao inclua Markdown. Pedido: '+json.dumps(question, ensure_ascii=False))


def parse(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('DUPLICATE_FIELD')
            result[key] = value
        return result
    value = json.loads(text, object_pairs_hook=unique)
    if not isinstance(value, dict) or set(value) != {'module', 'tests'}:
        raise ValueError('INVALID_PROJECT')
    files = []
    for key, name in [('module', 'solution.py'), ('tests', 'test_solution.py')]:
        code = value[key]
        if not isinstance(code, str) or not code.strip() or '\0' in code or len(code.encode()) > 12000:
            raise ValueError('INVALID_CODE')
        code = code.rstrip()+'\n'
        tree = ast.parse(code)
        if key == 'tests' and not any(isinstance(node, (ast.Assert, ast.Call)) and
                (isinstance(node, ast.Assert) or (isinstance(node.func, ast.Attribute) and node.func.attr.startswith('assert')))
                for node in ast.walk(tree)):
            raise ValueError('TEST_ASSERTION_REQUIRED')
        files.append({'path': name, 'text': code, 'sha': hashlib.sha256(code.encode()).hexdigest()})
    return {'id': uuid.uuid4().hex, 'files': files, 'syntax': 'AST_VALID', 'tests_executed': False}


def create_files(draft, ident, root):
    """GUI approval only; fixed names in an exclusive new directory, no overwrite."""
    from native_editor_bridge import checked_path
    if not isinstance(draft, dict) or ident != draft.get('id') or not isinstance(ident, str) or len(ident) != 32 or any(c not in '0123456789abcdef' for c in ident):
        raise ValueError('DRAFT_NOT_FOUND')
    if draft.get('ready',True) is not True:raise ValueError('PROJECT_INCOMPLETE')
    names=('index.html','styles.css','app.js') if draft.get('kind')=='WEB_STATIC' else ('solution.py','test_solution.py')
    files=draft.get('files')
    if not isinstance(files,list) or len(files)!=len(names):raise ValueError('DRAFT_CHANGED')
    for row,name in zip(files,names):
        if (not isinstance(row,dict) or row.get('path')!=name or not isinstance(row.get('text'),str)
                or not 0<len(row['text'].encode())<=12000
                or hashlib.sha256(row['text'].encode()).hexdigest()!=row.get('sha')):raise ValueError('DRAFT_CHANGED')
    root = Path(root).resolve()
    parent = root/'BRAINNET_GENERATED'
    parent.mkdir(exist_ok=True)
    parent = checked_path('BRAINNET_GENERATED', root)
    target = parent/ident
    target.mkdir(exist_ok=False)
    written = []
    try:
        for row, name in zip(files,names,strict=True):
            if row['path'] != name or hashlib.sha256(row['text'].encode()).hexdigest() != row['sha']:
                raise ValueError('DRAFT_CHANGED')
            p = target/name
            with p.open('xb') as stream:
                stream.write(row['text'].encode())
            written.append(p)
    except Exception:
        # No destructive rollback: report partial creation and leave evidence.
        raise ValueError('CREATE_INCOMPLETE')
    return {'ok': True, 'status': 'FILES_CREATED', 'paths': [p.relative_to(root).as_posix() for p in written], 'tests_executed': False}
