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


def test_no_initialization_and_no_subject():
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
