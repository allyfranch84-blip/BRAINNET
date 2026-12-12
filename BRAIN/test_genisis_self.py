import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from genisis_self import discover, identity_query, report_identity


@pytest.fixture
def bridge(monkeypatch):
    # Adapter doubles: no Windows sensors, model, or motor calls.
    def operational_state(b, model):
        return {'host': 'BRAINNET', 'profile': 'minimal', 'model': model or 'NOT_SELECTED',
                'model_role': 'UNKNOWN', 'capabilities': {'screen_observation': {'status': 'AVAILABLE_TO_REQUEST'}}}
    monkeypatch.setitem(sys.modules, 'operational_self', NS(operational_state=operational_state))
    return NS(_kernel=NS(vsa=object(), pdag=None, vision=None, get_foveal_attention=Mock(),
                         perceptual_present=NS(snapshot=Mock(return_value={'channels': {'spatial': {'status': 'OBSERVED', 'value': 'private'}}}))),
              _ear=NS(status=Mock(return_value={'state': 'IDLE'})),
              get_genesis_status=Mock(return_value={'status': 'SAMPLING', 'frames': 20}),
              _get_global_proprioception=Mock(), _move_desktop_cursor=Mock())


@pytest.mark.parametrize('q', ['Quem é você?', 'Como você se chama?', '/identidade', 'Você é um LLM?', 'O que você é?'])
def test_identity(q):
    assert identity_query(q)


@pytest.mark.parametrize('q', ['Quem é você e clique em YouTube', 'quem é a Brainnet?', 'explique identidade', '/identidade agora', ''])
def test_not_identity(q):
    assert not identity_query(q)


def test_live_changes_and_model_distinction(bridge):
    a = discover(bridge, {'model': 'qwen:1b'})
    bridge._kernel.pdag = object()
    bridge.get_genesis_status.return_value = {'status': 'STOPPED'}
    b = discover(bridge, {'model': 'other:3b'})
    assert a['host'] == b['host'] == 'BRAINNET'
    assert a['configured_model'] != b['configured_model']
    assert a['components']['memória procedural'] == 'NOT_INSTANTIATED'
    assert b['components']['memória procedural'] == 'INSTANTIATED'
    assert a['vision']['status'] == 'SAMPLING' and b['vision']['status'] == 'STOPPED'
    assert not b['model_used'] and not b['effect_verified'] and not b['consciousness_verified']


def test_no_lazy_initialization_or_actuation(bridge):
    r = report_identity(bridge, {'model': 'qwen:1b'})
    assert r['semantic_learning_blocked'] and not r['dispatched']
    assert 'private' not in str(r)
    bridge._kernel.get_foveal_attention.assert_not_called()
    bridge._get_global_proprioception.assert_not_called()
    bridge._move_desktop_cursor.assert_not_called()


def test_reader_failure_not_observation(bridge):
    bridge.get_genesis_status.side_effect = RuntimeError('private failure')
    bridge._ear.status.return_value = {'state': 'private unknown state'}
    s = discover(bridge, {})
    assert s['vision'] == {'reader': 'UNAVAILABLE', 'status': 'UNKNOWN'}
    assert s['audio']['status'] == 'UNKNOWN'
    assert 'private' not in str(s)


def test_ownership_distinct_from_causal_verification(bridge):
    row = {'id': 'agent_0', 'owner': 'BRAINNET', 'control': 'OWNED_LOGICAL', 'status': 'LAST_OBSERVED', 'position': (10, 20)}
    bridge._global_proprioception = NS(snapshot=lambda: {'status': 'OBSERVED', 'cursors': [row]})
    s = discover(bridge, {})
    assert s['body']['own_cursor_status'] == 'LAST_OBSERVED'
    assert s['body']['own_cursor_source'] == 'EXISTING_OWNERSHIP_REGISTRY'
    assert 'position' not in str(s) and not s['effect_verified']
    row['owner'] = 'HUMAN'
    assert discover(bridge, {})['body']['own_cursor_status'] == 'UNKNOWN'


def test_self_revision_tracks_real_changes(bridge):
    first = report_identity(bridge, {'model': 'qwen:1b'})
    assert first['self_revision']['baseline'] and first['self_revision']['revision'] == 1
    bridge._kernel.pdag = object()
    bridge.get_genesis_status.return_value = {'status': 'STOPPED'}
    second = report_identity(bridge, {'model': 'qwen:1b'})
    assert second['self_revision']['revision'] == 2
    assert {'property': 'vision.status', 'before': 'SAMPLING', 'now': 'STOPPED'} in second['self_revision']['changes']
    assert {'property': 'components.memória procedural', 'before': 'NOT_INSTANTIATED', 'now': 'INSTANTIATED'} in second['self_revision']['changes']
    assert second['reply'] != first['reply'] and 'mudanças' in second['reply']
    assert not second['self_revision']['learning_verified']


def test_stable_evidence_not_forced_to_change(bridge):
    first = report_identity(bridge, {})
    second = report_identity(bridge, {})
    third = report_identity(bridge, {})
    assert second['self_revision']['revision'] == first['self_revision']['revision']
    assert not second['self_revision']['changes'] and second['reply'] == third['reply']


def test_change_can_be_reversed(bridge):
    report_identity(bridge, {})
    bridge.get_genesis_status.return_value = {'status': 'STOPPED'}
    report_identity(bridge, {})
    bridge.get_genesis_status.return_value = {'status': 'SAMPLING'}
    last = report_identity(bridge, {})
    assert last['self_revision']['revision'] == 3
    assert {'property': 'vision.status', 'before': 'STOPPED', 'now': 'SAMPLING'} in last['self_revision']['changes']


def test_failed_provider_not_claimed_as_current(bridge):
    report_identity(bridge, {})
    bridge.get_genesis_status.side_effect = RuntimeError('private error')
    result = report_identity(bridge, {})
    assert {'property': 'vision.reader', 'before': 'READ', 'now': 'UNAVAILABLE'} in result['self_revision']['changes']
    assert 'Visão: estado não confirmado.' in result['reply']
    assert 'private' not in str(result)


def test_history_is_not_shared_across_bridges(bridge):
    other = NS(**vars(bridge))
    report_identity(bridge, {})
    assert report_identity(other, {})['self_revision']['baseline']


def test_external_result_cannot_mutate_baseline(bridge):
    r = report_identity(bridge, {})
    r['self_discovery']['vision']['status'] = 'STOPPED'
    assert not report_identity(bridge, {})['self_revision']['changes']


def test_video_signal_revised_without_content(bridge,tmp_path):
    import time
    from genisis_continuity import SelfContinuity
    bridge._genisis_continuity=SelfContinuity(tmp_path/'test.db')
    row={'generation':3,'video_signal':(3,time.monotonic(),'CHANGED','LAST_OBSERVED'),
         'url':'never_archive_url','caption':'never_archive_caption'}
    bridge._embedded_browser=NS(active='a',tabs={'a':row})
    first=report_identity(bridge,{})
    assert first['self_discovery']['video']=={'status':'CHANGED','audio':'LAST_OBSERVED'}
    row['generation']+=1
    second=report_identity(bridge,{})
    assert second['self_discovery']['video']['status']=='IDLE'
    assert any(c['property']=='video.status' for c in second['self_revision']['changes'])
    assert 'never_archive' not in str(first)+str(second)
    assert b'never_archive' not in (tmp_path/'test.db').read_bytes()
