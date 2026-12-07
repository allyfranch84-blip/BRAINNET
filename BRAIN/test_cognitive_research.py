"""Planned public research contract, synthetic sources and teacher, no network."""
import json
from cognitive_research import run,render

def test_contextual_identity_research_and_audit():
    root={'title':'Python (linguagem de programação)','url':'https://pt.wikipedia.org/?oldid=123',
          'extract':'Python é uma linguagem de programação. Python é usado em inteligência artificial. Python possui uma sintaxe legível.'}
    related={'title':'Inteligência artificial','url':'https://pt.wikipedia.org/?oldid=456',
             'extract':'Inteligência artificial é uma área da computação.'}
    calls=[];events=[];stages=[]
    def lookup(topic):
        calls.append(topic)
        return [root] if topic==root['title'] else [related] if topic==related['title'] else []
    def infer(stage,prompt):
        stages.append(stage)
        if stage=='plan':
            return json.dumps({'topic':root['title'],'interpretation':'Hipótese de erro de digitação',
                               'facets':[related['title'],'John Cleese']})
        if stage=='explain':
            return json.dumps({'claims':[
                {'facet':'definition','value':'linguagem de programação','claim':'Python é uma linguagem de programação.',
                 'source':1,'evidence':'Python é uma linguagem de programação.'},
                {'facet':'function','value':'inteligência artificial','claim':'Python é utilizado em inteligência artificial.',
                 'source':1,'evidence':'Python é usado em inteligência artificial.'},
                {'facet':'property','value':'velocidade','claim':'Python é sempre a linguagem mais rápida.',
                 'source':1,'evidence':'Python possui uma sintaxe legível.'},
                {'facet':'domain','value':'computação','claim':'Inteligência artificial pertence à computação.',
                 'source':2,'evidence':'Inteligência artificial é uma área da computação.'},
                {'facet':'effect','value':'invenção','claim':'Python inventou todos os computadores.',
                 'source':1,'evidence':'Trecho que não existe na fonte.'}]})
        return json.dumps({'supported':[1,2,4]})
    receipt=run('o que é phyton','phyton',['o que é engenharia de software'],lookup,infer,
                lambda:None,lambda s,m:events.append((s,m)))
    assert stages==['plan','explain','audit']
    assert calls==[root['title'],related['title']]
    assert receipt['identity_hypothesis'] and not receipt['identity_verified']
    assert receipt['status']=='PARTIAL' and receipt['rejected_claims']==2
    assert len(receipt['claims'])==3 and not receipt['facts_verified']
    assert 'sempre a linguagem mais rápida' not in render(receipt)
    assert 'inventou todos' not in render(receipt)
    assert 'interpretei' in render(receipt).casefold()
    assert {s for s,_ in events}>={'plan','identity','lookup','explain','verify','complete'}

def test_unrelated_results_do_not_become_identity():
    def infer(stage,prompt):
        assert stage=='plan'
        return json.dumps({'topic':'Python','interpretation':'Hipótese','facets':[]})
    receipt=run('o que é phyton','phyton',[],
                lambda topic:[{'title':'John Cleese','url':'https://pt.wikipedia.org/?oldid=123',
                               'extract':'John Cleese é um ator.'}],infer,lambda:None,lambda s,m:None)
    assert not receipt['claims'] and not receipt['sources']
    assert 'John Cleese' not in render(receipt)
