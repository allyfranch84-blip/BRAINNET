import json
from browser_attention_memory import (BrowserAttentionMemory,scene_from_layout,
    apply_prediction,episode_key)
from browser_context_read import viewport_evidence,prepare_attention,parse_interpretation,interpretation_prompt


def layout(topic='mouse',scale=1):
    def box(a):return [x*scale for x in a]
    return {'viewport':[1000*scale,800*scale],
        'text':[{'rect':box([30,20,80,40]),'text':'Menu','region':'peripheral'},
                {'rect':box([80,220,700,245]),'text':'A resposta principal explica o funcionamento do '+topic+'.','region':'content'},
                {'rect':box([80,260,700,285]),'text':'O conteúdo apresenta uma explicação complementar com detalhes do mecanismo.','region':'content'},
                {'rect':box([720,620,980,650]),'text':'Outras recomendações e vídeos com informações secundárias.','region':'other'}],
        'controls':[{'role':'searchbox','rect':box([200,20,650,60])},
                    {'role':'link','rect':box([80,700,400,730])}],
        'visual_regions':[{'kind':'IMG','rect':box([720,500,980,600])}]}


def train(memory):
    for i,topic in enumerate(('mouse','caneta','relógio')):
        scene=scene_from_layout(layout(topic))
        assert memory.learn(scene,episode=episode_key('tab',i),kind='search_answer',zones=['0:1'])


def test_structural_memory_generalizes_without_urls_or_text(tmp_path):
    path=tmp_path/'attention.json'
    m=BrowserAttentionMemory(path)
    train(m)
    saved=json.loads(path.read_text())
    assert len(saved['records'])==3
    assert not any(word in path.read_text() for word in ('mouse','caneta','relógio','https://'))
    reopened=BrowserAttentionMemory(path)
    scene=scene_from_layout(layout('motor elétrico',scale=1.5))
    p=reopened.predict(scene,episode=episode_key('new',1))
    assert p['mode']=='PREDICTED' and p['situation']=='search_answer'
    assert p['support']==3 and p['similarity']>.95
    current=apply_prediction(scene,p)
    assert any('motor elétrico' in r['text'] for r in current)
    assert all('vídeos' not in r['text'] for r in current)


def test_repeated_same_episode_is_not_independent_support():
    m=BrowserAttentionMemory()
    s=scene_from_layout(layout())
    episode=episode_key('tab',1)
    for _ in range(5):
        assert m.learn(s,episode=episode,kind='search_answer',zones=['0:1'])
    assert m.predict(s)['mode']=='EXPLORATION'


def test_selection_overrides_prediction():
    m=BrowserAttentionMemory()
    train(m)
    raw=layout()
    raw['text'][-1]['selected']=True
    s=scene_from_layout(raw)
    p=m.predict(s)
    assert p['mode']=='PREDICTED'
    assert apply_prediction(s,p) is None


def test_different_layout_does_not_force_learned_focus():
    m=BrowserAttentionMemory()
    train(m)
    raw=layout()
    raw['controls']=[{'role':'checkbox','rect':[900,600,950,650]}]
    raw['visual_regions']=[{'kind':'VIDEO','rect':[0,0,500,300]}]
    raw['text']=[{'rect':[700,600,980,650],'text':'Configuração de notificações','region':'other'}]
    assert m.predict(scene_from_layout(raw))['mode']=='EXPLORATION'


def test_current_evidence_is_narrowed_and_annotation_has_grounded_ids():
    m=BrowserAttentionMemory()
    train(m)
    evidence=viewport_evidence(layout('motor'),'https://example.org/')
    scene=evidence.pop('_attention_scene')
    evidence['attention']=prepare_attention(evidence,scene,m,episode_key('new',0),'o que está escrito?')
    assert evidence['attention']['mode']=='PREDICTED'
    assert evidence['attention']['candidates_focused']<evidence['attention']['candidates_total']
    prompt=interpretation_prompt('o que está escrito?',evidence)
    assert 'motor' in prompt and 'Outras recomendações' not in prompt
    invalid='{"answer":"texto","situation":"search_answer","evidence_ids":["999"]}'
    assert parse_interpretation(invalid,evidence) is None
    good='{"answer":"texto","situation":"search_answer","evidence_ids":["1"]}'
    assert parse_interpretation(good,evidence)['zones']==['0:1']


def test_periodic_exploration():
    m=BrowserAttentionMemory()
    train(m)
    s=scene_from_layout(layout())
    for _ in range(4):assert m.predict(s)['mode']=='PREDICTED'
    assert m.predict(s)['reason']=='PERIODIC_RECHECK'
