"""Real planner routing and static local file creation, fixture model responses only."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from editor_agent import project_kind,implementation_request,normalize_plan,create_files
from editor_generation import generate_project,validate_web_file,ProjectRejected
from neural_specialist import coding_hint
from owned_command_sequence import compile_sequence,execute_sequence

HTML='''<!DOCTYPE html><html lang="pt-BR"><head><title>Loja exemplo</title><link rel="stylesheet" href="styles.css"><script src="app.js" defer></script></head><body><main><article class="product" data-product="a"><h2>Produto exemplo</h2><button id="add">Adicionar</button></article><section id="cart">Total</section></main></body></html>'''
CSS='body { background: #111; color: white; } .product { padding: 16px; } @media (max-width: 600px) { main { display: block; } }'
JS='const add = document.querySelector("#add"); const cart = document.querySelector("#cart"); let n = 0; add.addEventListener("click", () => { cart.textContent = "Itens: " + (++n); });'

def result(text,reason='stop',model='coder'):
    return SimpleNamespace(text=text,finish_reason=reason,model=model,output_tokens=42)

@pytest.mark.parametrize('q',['faz um site de vendas','faça uma loja virtual','crie uma página web','construa um aplicativo web'])
def test_short_objective_routes_to_web_project(q):
    assert project_kind(q)=='WEB_STATIC'
    assert implementation_request(q)
    assert coding_hint(q)

@pytest.mark.parametrize('q',['abra o site de vendas','como funciona um site de vendas?','edite o site existente','pesquise sites de vendas','crie um programa no arquivo existente'])
def test_not_a_project_creation(q):
    assert project_kind(q) is None

def test_general_python_creation_not_explicit_language():
    assert project_kind('faz uma calculadora simples')=='PYTHON'

def test_plan_constraints_and_dependencies():
    p=normalize_plan('faz um site de vendas','WEB_STATIC',
        json.dumps({'goal':'Loja virtual','requirements':['Lista de itens','Adicionar ao carrinho'],
        'acceptance':['Mostrar lista','Atualizar total'],'assumptions':['Sem marca especificada']}))
    assert p['source']=='MODEL_PROPOSAL_WITH_CAPABILITY_CONSTRAINTS'
    assert p['profile']=='STORE_FRONT' and not p['action_authorized']
    assert p['files']==['index.html','styles.css','app.js']
    assert p['stages'][2]['depends_on']==['PLAN','FILE_1']
    assert set(p['stages'][-1]['depends_on'])=={'FILE_1','FILE_2','FILE_3'}
    assert any('Sem pagamento real' in x for x in p['requirements'])

def test_web_generation_plan_before_code_and_real_write_only_after_approval(tmp_path):
    calls=[];progress=[]
    def infer(prompt,model):
        calls.append((prompt,model));return result([HTML,CSS,JS][len(calls)-1])
    def planner(prompt):
        assert not calls
        return result('{"goal":"Loja","requirements":["Catálogo","Carrinho"],"acceptance":["Total","Responsivo"],"assumptions":[]}',model='tiny')
    d=generate_project('faz um site de vendas',infer,lambda:None,kind='WEB_STATIC',plan_infer=planner,progress=lambda *a:progress.append(a))
    assert [x['path'] for x in d['files']]==['index.html','styles.css','app.js']
    assert len(calls)==3 and calls[0][1] is None and calls[1][1]=='coder'
    assert HTML in calls[1][0] and HTML in calls[2][0]
    assert d['plan']['stages'][-1]['status'] in ('STATIC_VERIFIED','PARTIAL')
    assert not d['runtime_verified'] and not d['tests_executed']
    assert not list(tmp_path.iterdir())
    out=create_files(d,d['id'],tmp_path)
    assert out['status']=='FILES_CREATED'
    assert (tmp_path/out['paths'][0]).read_text().strip()==HTML
    assert set(x.rsplit('/',1)[-1] for x in out['paths'])=={'index.html','styles.css','app.js'}

def test_plan_invalid_uses_bounded_profile_and_single_repair():
    responses=iter([result('<html>invalid'),result(HTML),result(CSS),result(JS)])
    d=generate_project('faz um site de vendas',lambda *a:next(responses),lambda:None,kind='WEB_STATIC',
                       plan_infer=lambda _:result('not JSON'),progress=lambda *a:None)
    assert d['plan']['source']=='CAPABILITY_PROFILE'
    assert len(d['generation_attempts'])==4
    assert d['generation_attempts'][0]['status']=='HTML_REQUIRED_STRUCTURE'

def test_external_and_mismatched_reference_rejected():
    p=normalize_plan('faz um site de vendas','WEB_STATIC')
    for code in [HTML.replace('app.js','https://example.org/app.js'),HTML.replace('src="app.js"','src="index.html"')]:
        with pytest.raises(ProjectRejected):validate_web_file(result(code),'index.html',p)
    with pytest.raises(ProjectRejected):validate_web_file(result('fetch("/private");document.querySelector("x");'),'app.js',p)

def test_python_legacy_still_has_plan_when_requested():
    calls=iter([result('def f(): return 1'),result('from solution import f\ndef test_f(): assert f()==1')])
    d=generate_project('faz uma calculadora',lambda *a:next(calls),lambda:None,kind='PYTHON',plan_infer=lambda _:result('invalid'))
    assert d['syntax']=='AST_VALID' and d['plan']['kind']=='PYTHON'
    assert all(x['status']=='COMPLETE' for x in d['plan']['stages'][:-1]) and d['plan']['stages'][-1]['status']=='STATIC_VERIFIED'

def test_compound_cursor_plans_verify_before_advancing():
    p=compile_sequence('mova o mouse para a direita e depois para cima')
    assert p['status']=='READY' and len(p['steps'])==2
    motor=Mock(return_value={'status':'GOAL_UNVERIFIED'})
    r=execute_sequence(p,motor,lambda:None)
    assert motor.call_count==1 and r['status']!='EFFECT_VERIFIED'

def test_actual_entrypoint_prioritizes_project_and_compound_cursor():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_send_command_observed')
    src=ast.unparse(fn)
    assert src.index('result = self._prepare_editor_project(text, task_budget, resume=project_resume, scope=command_chat_scope)')<src.index('result = deliberate(self, text,')
    assert src.index('result = self._run_owned_sequence_direct(owned_sequence, task_budget)')<src.index('result = deliberate(self, text,')
