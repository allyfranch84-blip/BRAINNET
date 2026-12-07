"""AC-01 acquisition/recall in a temporary H-MEM index; no live browser."""
import json
from concept_acquisition import acquire, recall, render, source_material, units
from moac_conceptual_memory import ConceptualIndex


def proposal(subject,predicate,obj,evidence,*,negative=False,conditions=()):
    return {'subject':subject,'predicate':predicate,'object':obj,'evidence':evidence,
            'negative':negative,'number':'singular','conditions':list(conditions),'context':''}


def test_indexed_definition_and_association(tmp_path):
    path=tmp_path/'hmem.db'
    idx=ConceptualIndex(path)
    text='Python é uma linguagem de programação. Engenharia de software utiliza Python. Inteligência artificial utiliza Python.'
    rows=[proposal('Python','is_a','linguagem de programação','Python é uma linguagem de programação.'),
          proposal('Engenharia de software','uses','Python','Engenharia de software utiliza Python.'),
          proposal('Inteligência artificial','uses','Python','Inteligência artificial utiliza Python.')]
    calls=[]
    def teacher(prompt):
        calls.append(prompt)
        return json.dumps({'relations':rows},ensure_ascii=False)
    materials=source_material(text,{'status':'CONVERSATION','dispatched':False,'supplied_material':True})
    acquired=acquire(idx,'chat-a',materials,lambda:None,teacher)
    assert acquired['added']>=3 and len(calls)==1
    assert acquire(idx,'chat-a',materials,lambda:None,teacher)['status']=='ALREADY_INDEXED'
    assert len(calls)==1
    cold=ConceptualIndex(path,read_only=True)
    definition=recall(cold,'chat-a','Python',lambda:None)
    assert definition['kind']=='definition'
    assert 'linguagem de programação' in render(definition)
    associated=recall(cold,'chat-a','engenharia de software',lambda:None,other='inteligência artificial')
    assert ['engenharia de software','python','inteligência artificial'] in associated['connections']
    assert len(associated['edges'])>=2
    assert recall(cold,'chat-b','Python',lambda:None) is None


def test_observed_sources_and_unsupported_teacher_claims():
    text='Nera é uma linguagem experimental.'
    result={'status':'OBSERVED','dispatched':False,'document_evidence':{
        'status':'OBSERVED','blocks':[{'text':text}],'url':'https://example.invalid'}}
    assert source_material('leia a página',result)==(('browser_observation',text),)
    assert source_material('texto',{'status':'CONVERSATION','reply':text,'dispatched':False})==()
    fake=proposal('Nera','causes','invenção','Trecho inventado.')
    found,_=units(text,'chat-a',lambda prompt:json.dumps({'relations':[fake]}))
    assert all(r['roles']['predicate']!='causes' for r in found)
    assert all(text[r['start']:r['end']] for r in found)


def test_qualified_negative_not_promoted_to_association(tmp_path):
    idx=ConceptualIndex(tmp_path/'hmem.db')
    text='Nera não utiliza Zota. Luma utiliza Zota se autorizada.'
    rows=[proposal('Nera','uses','Zota','Nera não utiliza Zota.',negative=True),
          proposal('Luma','uses','Zota','Luma utiliza Zota se autorizada.',conditions=('se autorizada',))]
    acquire(idx,'chat-a',(('user_material',text),),lambda:None,lambda p:json.dumps({'relations':rows}))
    cold=ConceptualIndex(idx.db_path,read_only=True)
    assert recall(cold,'chat-a','Nera',lambda:None,other='Luma') is None
