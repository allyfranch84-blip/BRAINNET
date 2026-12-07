"""W7b.2: shared episode path with controlled stored evidence, no native sensing."""
from copy import deepcopy
import sys
from types import SimpleNamespace
import unicodedata
import pytest
from shared_episode_recall import recall_shared_episode
from wave_supramodal_anchor import derive_anchors


@pytest.fixture(autouse=True)
def normalized(monkeypatch):
    # Same normalization rule as the existing conceptual index.
    monkeypatch.setitem(sys.modules,'moac_conceptual_memory',SimpleNamespace(
        normalized=lambda v:' '.join(unicodedata.normalize('NFC',v).casefold().split())))


def row(uid, modality, *, subject='ui:window', label='janela', scope='chat',
        reference='episode:ep', polarity='positive'):
    return {'scope':scope,'reference':reference,'unit_id':uid,'source_id':'s:'+uid,
            'kind':'relation','evidence':'stored '+uid,
            'roles':{'episode':'ep','subject':subject,'subject_label':label,
                     'object':'ui:frame','object_label':'moldura','predicate':'has_part',
                     'polarity':polarity,'modality':modality,'evidence_ref':'e:'+uid}}


class Memory:
    def __init__(self):
        self.episodes=[row('visual','visual'),row('language','text')]
        self.related=[row('related','structural',reference='document:1')]
        self.calls=[]
        self.truncated=False
    def receipt(self,scope,value,role,rows,truncated=False):
        return {'scope':scope,'value':value,'role':role,'candidates':rows,
                'truncated':truncated,'status':'TRUNCATED' if truncated else 'CANDIDATES' if rows else 'NO_MATCH'}
    def recall_episode_concepts(self,scope,value,*,role,limit):
        return self.receipt(scope,value,role,[r for r in self.episodes if r['roles'].get(role)==value])
    def recall_concept(self,scope,value,*,role,limit):
        self.calls.append((scope,role,value,limit))
        return self.receipt(scope,value,role,self.related,self.truncated)
    def get_episodic_node(self,ep):
        return {'node_id':ep,'session_id':'chat','context':'ordinary'}


def recall(m, cues=(('subject_label','janela'),), **kw):
    return recall_shared_episode(m,'chat',cues,expand_label_anchors=True,**kw)


def test_label_to_stored_id_connects_visual_language_and_structural_proposal():
    m=Memory(); baseline=recall_shared_episode(m,'chat',[('subject_label','janela')])
    assert baseline['related']['status']=='NO_CANONICAL_CUE' and not m.calls
    r=recall(m)
    assert m.calls==[('chat','subject','ui:window',8)]
    assert [x['unit_id'] for x in r['related']['references']]==['related']
    assert r['episode']==baseline['episode']
    assert r['supramodal']['derived_anchors']==1
    assert not r['identity_verified'] and not r['execution_authorized']


def test_same_label_different_ids_in_one_episode_abstains():
    m=Memory(); m.episodes[1]['roles']['subject']='building:window'
    r=recall(m)
    assert r['supramodal']['status']=='AMBIGUOUS_LABEL'
    assert r['related']['status']=='NO_CANONICAL_CUE' and not m.calls


def test_conflicts_and_multiple_episodes_never_expand():
    m=Memory(); m.episodes[1]['roles']['polarity']='negative'
    assert recall(m)['related']['status']=='CONFLICTING_PROPOSALS' and not m.calls
    m=Memory(); m.episodes[1]['roles']['episode']='ep2'; m.episodes[1]['reference']='episode:ep2'
    assert recall(m)['status']=='AMBIGUOUS' and not m.calls


def test_duplicate_cues_and_explicit_anchor_not_repeated():
    m=Memory(); r=recall(m,(('subject_label','janela'),('subject','ui:window'),('subject_label','janela')))
    assert r['related']['status']=='CANDIDATES' and len(m.calls)==1


def test_derived_anchor_never_nominates_procedure():
    m=Memory(); r=recall(m,skill_concept='ui:window',pdag=object())
    assert r['procedural']['status']=='EXPLICIT_CANONICAL_ANCHOR_REQUIRED'


def test_related_scope_truncation_and_wrong_key_fail_closed():
    m=Memory(); m.related[0]['scope']='other'
    assert recall(m)['related']=={'status':'UNAVAILABLE','references':[]}
    m=Memory(); m.truncated=True
    assert recall(m)['related']=={'status':'TRUNCATED','references':[]}
    m=Memory(); m.related[0]['roles']['subject']='building:window'
    assert recall(m)['related']=={'status':'UNAVAILABLE','references':[]}


def test_invalid_modalities_missing_source_or_evidence_reject():
    ep=recall(Memory())['episode']
    for mutate in (lambda e:e['conceptual'][0]['roles'].update(modality='invented'),
                   lambda e:e['conceptual'][0]['roles'].pop('evidence_ref'),
                   lambda e:e['semantic'][0].update(source_id='other'),
                   lambda e:e['semantic'][0].update(text='')):
        other=deepcopy(ep); mutate(other)
        assert derive_anchors(other,[('subject_label','janela')])==((), 'INVALID_EVIDENCE')


def test_object_label_uses_object_role_not_subject():
    m=Memory(); r=recall(m,(('object_label','moldura'),))
    assert m.calls==[('chat','object','ui:frame',8)]
    assert r['related']['references'][0]['anchor']=={'role':'object','value':'ui:frame'}


def test_existing_chat_route_opt_in_and_scope(monkeypatch,tmp_path):
    import episode_chat_recall as chat
    path=tmp_path/'controlled.db'; path.write_bytes(b'fixture')
    m=Memory()
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    monkeypatch.setattr(chat,'ScopedEpisodeReader',lambda *args:m)
    monkeypatch.delenv('BRAINNET_WAVES_SUPRAMODAL_RECALL',raising=False)
    baseline=chat.reconstruct_chat(host,'janela',default_path=path,scope_available=lambda s:s=='chat')
    assert 'NO_CANONICAL_CUE' in baseline['reply'] and not m.calls
    monkeypatch.setenv('BRAINNET_WAVES_SUPRAMODAL_RECALL','1')
    r=chat.reconstruct_chat(host,'janela',default_path=path,scope_available=lambda s:s=='chat')
    assert 'Unidade conceitual relacionada (proposta): related' in r['reply']
    assert r['status']=='RECALLED_PROPOSALS' and not r['dispatched']
    assert 'Identidade não verificada' in r['reply'] and path.read_bytes()==b'fixture'
    assert chat.reconstruct_chat(host,'janela',default_path=path,scope_available=lambda s:False)['status']=='UNAVAILABLE'


def test_scope_switch_during_lookup_hides_result(monkeypatch,tmp_path):
    import episode_chat_recall as chat
    path=tmp_path/'controlled.db'; path.touch()
    m=Memory(); host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    read=m.recall_concept
    def switched(*args,**kw):
        host._active_workspace_chat='other'
        return read(*args,**kw)
    m.recall_concept=switched
    monkeypatch.setattr(chat,'ScopedEpisodeReader',lambda *args:m)
    monkeypatch.setenv('BRAINNET_WAVES_SUPRAMODAL_RECALL','1')
    r=chat.reconstruct_chat(host,'janela',default_path=path,scope_available=lambda s:True)
    assert r['status']=='UNAVAILABLE' and 'related' not in r['reply'] and not r['dispatched']
