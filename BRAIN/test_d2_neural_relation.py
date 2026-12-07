"""D2 relation planning tests: synthetic teacher and public article fixtures."""
import json
from cognitive_research import relation_question, run_relation, render

QUESTION='Qual a relação entre Python e IA?'
PYTHON={'title':'Python (linguagem de programação)','url':'https://pt.wikipedia.org/?oldid=101',
        'extract':'Python é uma linguagem de programação. Python é utilizado em inteligência artificial. Python possui sintaxe legível.'}
AI={'title':'Inteligência artificial','url':'https://pt.wikipedia.org/?oldid=102',
    'extract':'Inteligência artificial é uma área da computação.'}

def claim(facet,value,text,source):
    return {'facet':facet,'value':value,'claim':text,'source':source,'evidence':text}

def proposal(targets,decision='investigate'):
    return {'decision':decision,'targets':targets,'summary':'Resolver entidades e investigar a relação.',
            'focus':['Aplicações','Limites da relação']}

def target(i,title):
    return {'index':i,'title':title}

def exercise(*,relation_supported=True):
    requests=[];stages=[];events=[]
    pair=relation_question(QUESTION)
    assert pair==('python','ia')
    def lookup(title):
        requests.append(title)
        return [PYTHON] if title==PYTHON['title'] else [AI] if title==AI['title'] else []
    def infer(stage,prompt):
        stages.append(stage)
        payload=json.loads(prompt[prompt.index('{'):]) if stage=='relation_plan' else {}
        if stage=='relation_plan':
            assert payload['memory_state']['status']=='INSUFFICIENT_COVERAGE'
            if len(stages)==1:
                assert payload['missing']==[0,1]
                return json.dumps(proposal([target(1,'IA'),target(0,PYTHON['title'])]))
            assert payload['missing']==[1]
            assert payload['previous_attempts'][0]['status']=='MISSING'
            return json.dumps(proposal([target(1,AI['title'])]))
        if stage=='explain':
            return json.dumps({'claims':[
                claim('definition','linguagem de programação','Python é uma linguagem de programação.',1),
                claim('function','inteligência artificial','Python é utilizado em inteligência artificial.',1),
                claim('property','sintaxe','Python possui sintaxe legível.',1),
                claim('domain','computação','Inteligência artificial é uma área da computação.',2),
                claim('effect','invenção','Python inventou todos os computadores.',1)]})
        return json.dumps({'supported':[1,2,3,4],'relation_claims':[2] if relation_supported else [1]})
    receipt=run_relation(QUESTION,pair,[],{'status':'INSUFFICIENT_COVERAGE'},lookup,infer,
                         lambda:None,lambda s,m:events.append((s,m)))
    assert stages==['relation_plan','relation_plan','explain','relation_audit']
    assert requests==['IA',PYTHON['title'],AI['title']]
    assert any(s=='replan' for s,_ in events)
    assert len(receipt['claims'])==4 and receipt['rejected_claims']==1
    assert receipt['identity_hypothesis'] and not receipt['identity_verified']
    assert not receipt['facts_verified']
    assert 'inventou' not in render(receipt)
    return receipt

def test_replanning_uses_actual_failed_lookup():
    receipt=exercise()
    assert receipt['status']=='SOURCE_SUPPORTED' and receipt['relation_claims']==[2]

def test_two_definitions_do_not_establish_a_relation():
    receipt=exercise(relation_supported=False)
    assert receipt['status']=='PARTIAL' and not receipt['relation_claims']
    assert 'Relação ainda não sustentada' in render(receipt)

def test_private_and_unrelated_targets_are_rejected():
    assert relation_question('Qual a relação entre meu arquivo e Python?')==()
    assert relation_question('Qual a relação entre DNS e rede?')==('dns','rede')
    calls=[]
    def infer(stage,prompt):
        return json.dumps(proposal([target(0,'John Cleese'),target(1,AI['title'])]))
    try:
        run_relation(QUESTION,('python','ia'),[],{},lambda t:calls.append(t),infer,lambda:None,lambda s,m:None)
    except ValueError as exc:
        assert str(exc)=='RELATION_TARGET_IDENTITY'
    else:
        raise AssertionError('unrelated title accepted')
    assert not calls

def test_model_can_request_clarification_without_lookup():
    calls=[]
    receipt=run_relation(QUESTION,('python','ia'),[],{},lambda t:calls.append(t),
        lambda s,p:json.dumps(proposal([],decision='clarify')),lambda:None,lambda s,m:None)
    assert receipt['status']=='INCOMPLETE' and not receipt['claims'] and not calls

def test_cancel_before_lookup():
    calls=[]
    def check():
        if calls:raise RuntimeError('cancelled')
    def infer(stage,prompt):
        calls.append('inference')
        return json.dumps(proposal([target(0,PYTHON['title']),target(1,AI['title'])]))
    try:
        run_relation(QUESTION,('python','ia'),[],{},lambda t:calls.append(t),infer,check,lambda s,m:None)
    except RuntimeError as exc:
        assert str(exc)=='cancelled'
    else:raise AssertionError('cancel not propagated')
    assert calls==['inference']
