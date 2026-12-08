from types import SimpleNamespace

import pytest

from cognitive_context import shared_public_planning_memory
from moac_conceptual_memory import PUBLIC_SCOPE


def bridge(memory=None):
    return SimpleNamespace(_kernel=SimpleNamespace(_kiwix_hmem=memory))


def row(subject='dobradica', **extra):
    return {'scope': PUBLIC_SCOPE, 'source_kind': 'public', 'kind': 'relation',
            'roles': {'subject': subject, 'predicate': 'has_part', 'object': 'eixo'},
            'unit_id': 'a' * 64, 'facts_verified': False,
            'execution_authorized': False, 'evidence': 'raw passage',
            **extra}


class Memory:
    def __init__(self):
        self.calls = []

    def recall_concept(self, scope, subject, **kwargs):
        self.calls.append((scope, subject, kwargs))
        return {'status': 'CANDIDATES', 'candidates': [
            row(subject), row(subject, scope='private'), row(subject, facts_verified=True)]}


def test_no_initialization_and_no_subject(tmp_path,monkeypatch):
    import cognitive_context as context
    monkeypatch.setattr(context,'__file__',str(tmp_path/'cognitive_context.py'))
    assert shared_public_planning_memory(bridge(), [{'subject': 'x'}])['status'] == 'NOT_INITIALIZED'
    memory = Memory()
    assert shared_public_planning_memory(bridge(memory), [])['status'] == 'NO_NOMINATED_SUBJECT'
    assert memory.calls == []


def test_public_only_bounded_and_no_raw_evidence():
    memory = Memory()
    result = shared_public_planning_memory(bridge(memory), [
        {'subject': ' DOBRADICA '}, {'subject': 'dobradica'},
        {'subject': 'porta'}, {'subject': 'terceiro'}])
    assert result['status'] == 'CANDIDATES'
    assert memory.calls == [(PUBLIC_SCOPE, 'dobradica', {'role': 'subject', 'limit': 4, 'source_kind': 'public'}),
                            (PUBLIC_SCOPE, 'porta', {'role': 'subject', 'limit': 4, 'source_kind': 'public'})]
    assert len(result['candidates']) == 2
    assert 'raw passage' not in repr(result) and 'private' not in repr(result)
    assert result['action_authorized'] is result['facts_verified'] is result['identity_verified'] is False


def test_error_drops_partial_candidates():
    class Broken(Memory):
        def recall_concept(self, scope, subject, **kwargs):
            if subject == 'porta':
                raise ValueError('SOURCE_CORRUPT')
            return super().recall_concept(scope, subject, **kwargs)
    result = shared_public_planning_memory(bridge(Broken()), [{'subject': 'dobradica'}, {'subject': 'porta'}])
    assert result['status'] == 'UNAVAILABLE'
    assert result['candidates'] == []


def test_truncation_remains_explicit():
    class Truncated(Memory):
        def recall_concept(self, scope, subject, **kwargs):
            return {'status': 'TRUNCATED', 'candidates': [row(subject)]}
    result = shared_public_planning_memory(bridge(Truncated()), [{'subject': 'dobradica'}])
    assert result['status'] == 'TRUNCATED'
    assert len(result['candidates']) == 1


def test_cancel_after_lookup_is_not_swallowed():
    memory = Memory()
    checks = []
    def check():
        checks.append(1)
        if len(checks) == 2:
            raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        shared_public_planning_memory(bridge(memory), [{'subject': 'dobradica'}], check)
    assert len(memory.calls) == 1


def test_both_planners_share_existing_snapshot_without_poll(monkeypatch):
    import moac_taught_relations
    from cognitive_context import deliberation_context
    memory = Memory()
    host = bridge(memory)
    host._kernel.perceptual_present = SimpleNamespace(
        snapshot=lambda: pytest.fail('unexpected second capture'))
    monkeypatch.setattr(moac_taught_relations, 'reviewed_planning_relations',
                        lambda request, check: ({'subject': 'dobradica'},))
    snapshot = {'version': 42, 'channels': {'windows': {'status': 'UNAVAILABLE'}}}
    result = deliberation_context(host, 'objetivo', None, snapshot=snapshot)
    assert result['perceptual_version'] == 42
    assert result['public_memory']['status'] == 'CANDIDATES'
    assert result['action_authorized'] is False
    assert result['desktop']['windows'] == []


def _public_fixture(tmp_path, *, qualified=False, negative=False):
    from moac_conceptual_memory import ConceptualIndex
    from moac_semantic import source_candidates
    p=tmp_path/'hmem_memory.db'
    idx=ConceptualIndex(p)
    source={'title':'Dobradiça','url':'https://pt.wikipedia.org/?oldid=12345',
            'extract':'Dobradiça contém um eixo.'}
    candidates,_=source_candidates([source],PUBLIC_SCOPE)
    assert candidates
    assert idx.ingest_public(PUBLIC_SCOPE,source,candidates,origin_scope='chat-a')['added']==1
    text='Dobradiça contém um elemento de teste.'
    idx.ingest('private',kind='document',reference='private-fixture',label='private',
               text=text,proposals=[dict(kind='relation',roles=dict(subject='dobradiça',
                   predicate='has_part',object='segredo'),gloss='',start=0,end=len(text))])
    if qualified or negative:
        roles=dict(subject='dobradiça',predicate='has_part',object='outro eixo',
                   polarity='negative' if negative else 'positive')
        if qualified:roles['qualifier']='sob condição'
        idx.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid=12346',
                   label='Dobradiça',text=text,origin_scope='chat-a',proposals=[dict(kind='relation',roles=roles,
                       gloss='',start=0,end=len(text))])
    return p


def test_minimum_profile_existing_public_index_into_planner(tmp_path,monkeypatch):
    import cognitive_context as context
    import moac_taught_relations
    from hashlib import sha256
    p=_public_fixture(tmp_path)
    before=sha256(p.read_bytes()).digest()
    monkeypatch.setattr(context,'__file__',str(tmp_path/'cognitive_context.py'))
    monkeypatch.setattr(moac_taught_relations,'reviewed_planning_relations',
                        lambda request,check:({'subject':'dobradiça'},))
    host=bridge()
    snapshot={'version':7,'channels':{'windows':{'status':'UNAVAILABLE'}}}
    r=context.deliberation_context(host,'objetivo com dobradiça',None,snapshot=snapshot)
    receipt=r['public_memory']
    assert receipt['status']=='CANDIDATES' and len(receipt['candidates'])==1
    assert receipt['candidates'][0]['predicate']=='has_part'
    assert 'eixo' in receipt['candidates'][0]['object']
    assert r['perceptual_version']==7 and not r['action_authorized']
    assert 'segredo' not in repr(r) and 'raw passage' not in repr(r)
    assert host._kernel._kiwix_hmem is None
    assert sha256(p.read_bytes()).digest()==before


def test_missing_public_index_does_not_create_database(tmp_path,monkeypatch):
    import cognitive_context as context
    monkeypatch.setattr(context,'__file__',str(tmp_path/'cognitive_context.py'))
    assert context.shared_public_planning_memory(bridge(),[{'subject':'dobradiça'}])['status']=='NOT_INITIALIZED'
    assert not (tmp_path/'hmem_memory.db').exists()


@pytest.mark.parametrize('kind',['negative','qualified'])
def test_real_index_never_projects_negative_or_qualified_as_positive(tmp_path,monkeypatch,kind):
    import cognitive_context as context
    p=_public_fixture(tmp_path,negative=kind=='negative',qualified=kind=='qualified')
    monkeypatch.setattr(context,'__file__',str(tmp_path/'cognitive_context.py'))
    result=context.shared_public_planning_memory(bridge(),[{'subject':'dobradiça'}])
    assert result['status']=='BLOCKED_EVIDENCE' and result['candidates']==[]
    assert not result['action_authorized']
