"""Unit tests with explicit doubles; real P62/H-MEM test is separate."""
from dataclasses import dataclass
import hashlib
import sys
from types import SimpleNamespace

import pytest

from reconstructive_probe import remember, recall, associative_hint


@dataclass(frozen=True)
class Relation:
    subject: str
    predicate: str
    object: str
    scope: str
    negative: bool = False


@dataclass(frozen=True)
class Proposal:
    relation: Relation
    origin: object


class IndexDouble:
    def __init__(self):
        self.rows = {}
        self.spans = {}

    def ingest(self, scope, *, kind, reference, label, text, proposals):
        sid = hashlib.sha256(text.encode()).hexdigest()
        for i, p in enumerate(proposals):
            uid = f'{sid}:{i}'
            self.rows[scope, uid] = dict(source_id=sid, unit_id=uid, roles=p['roles'])
            self.spans[scope, uid] = text[p['start']:p['end']]
        return {'source_id': sid}

    def query(self, scope, value, *, role, limit, source_kind):
        return [row for (s, _), row in self.rows.items() if s == scope and row['roles'].get(role) == value][:limit]

    def evidence(self, scope, unit_id):
        return self.spans.get((scope, unit_id))


@pytest.fixture
def lab(monkeypatch):
    # These are test doubles, not the project's actual H-MEM/FHRR/visual codec.
    monkeypatch.setitem(sys.modules, 'abstract_understanding', SimpleNamespace(
        Relation=Relation, Proposal=Proposal, relation_vector=lambda r, v: (r.key if hasattr(r, 'key') else r.subject, r.negative)))
    node = dict(node_id='episode-1', session_id='lab', context='moac-contours-1')
    idx = IndexDouble()
    memory = SimpleNamespace(db_path='hmem_test.db', conceptual_index=idx,
                             get_episodic_node=lambda key: node if key == 'episode-1' else None)
    p = Proposal(Relation('door', 'enables', 'passage', 'lab'), SimpleNamespace(modality='visual', evidence_id='frame-1'))
    q = Proposal(Relation('door', 'causes', 'rain', 'lab', True), SimpleNamespace(modality='text', evidence_id='text-1'))
    return memory, node, [(p, 'A door permits passage.'), (q, 'The door does not cause rain.')]


def test_linked_views(lab):
    memory, _, statements = lab
    receipt = remember(memory, 'lab', 'episode-1', statements)
    out = recall(memory, 'lab', 'episode-1', receipt)
    assert out['semantic'][0]['text'] == statements[0][1]
    assert out['conceptual'][1]['negative'] is True
    assert out['conceptual'][0]['evidence'] == out['semantic'][0]['evidence']
    assert not out['facts_verified'] and not out['execution_authorized']
    assert out['audio']['status'] == 'NOT_IMPLEMENTED'
    assert out['visual']['status'] == 'NOT_REQUESTED'
    assert remember(memory, 'lab', 'episode-1', statements) == receipt


def test_scope_and_operational_guard(lab):
    memory, _, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    with pytest.raises(ValueError, match='EPISODE_UNAVAILABLE'):
        recall(memory, 'other', 'episode-1', r)
    memory.db_path = 'hmem_memory.db'
    with pytest.raises(ValueError, match='EXPERIMENTAL_HMEM_REQUIRED'):
        remember(memory, 'lab', 'episode-1', statements)


def test_source_missing(lab):
    memory, _, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    memory.conceptual_index.spans.clear()
    with pytest.raises(ValueError, match='EVIDENCE_UNAVAILABLE'):
        recall(memory, 'lab', 'episode-1', r)


def test_evidence_corruption(lab):
    memory, _, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    idx = memory.conceptual_index
    first = next(iter(idx.spans))
    idx.spans[first] = idx.spans[first].replace('permits passage', 'causes harm')
    with pytest.raises(ValueError, match='EVIDENCE_MISMATCH'):
        recall(memory, 'lab', 'episode-1', r)


def test_source_identity_and_count(lab):
    memory, _, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    for wrong in (dict(r, count=1), dict(r, source_id='other')):
        with pytest.raises(ValueError, match='INCOMPLETE_RECONSTRUCTION'):
            recall(memory, 'lab', 'episode-1', wrong)


def test_visual_dispatch_and_inconclusive(lab, monkeypatch):
    memory, node, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    marker = object()
    monkeypatch.setitem(sys.modules, 'moac_visual_codec', SimpleNamespace(
        recall_scene=lambda m, e, s: (marker, {'consistent': False})))
    v = recall(memory, 'lab', 'episode-1', r, visual=True)['visual']
    assert v['status'] == 'INCONCLUSIVE' and v['image'] is marker
    assert not v['original_raster_verified']
    node['context'] = 'text-only'
    assert recall(memory, 'lab', 'episode-1', r, visual=True)['visual']['status'] == 'UNAVAILABLE'


def test_associative_hint_delegates(lab):
    memory, _, statements = lab
    r = remember(memory, 'lab', 'episode-1', statements)
    out = recall(memory, 'lab', 'episode-1', r)
    vsa = SimpleNamespace(bundle=lambda vectors: tuple(vectors))
    assert associative_hint(out, 'lab', vsa) == (('door', False), ('door', True))


def test_real_index_visual_and_fhrr_after_reopen(tmp_path):
    """Run with PYTHONPATH=BRAIN in a checkout; no mocks and no operational data."""
    pytest.importorskip('hmem_engine')
    from hmem_engine import HMemEngine
    from hyperdimensional import FHRRHyperdimensionalEngine
    from abstract_understanding import Relation, Observation, Proposal
    from moac_visual_codec import remember_scene
    from PIL import Image, ImageDraw, ImageChops
    path = str(tmp_path / 'hmem_test.db')
    image = Image.new('RGB', (80, 60), 'white')
    ImageDraw.Draw(image).rectangle((10, 10, 30, 30), fill='navy')
    vsa = FHRRHyperdimensionalEngine(dimension=256)
    mem = HMemEngine(vsa, path)
    try:
        eid = remember_scene(mem, image, 'lab', 1)
        p = Proposal(Relation('region:0', 'is_a', 'rectangle', 'lab'), Observation('visual', eid))
        statements = [(p, 'A região é uma candidata a retângulo.')]
        r = remember(mem, 'lab', eid, statements)
        assert remember(mem, 'lab', eid, statements) == r
    finally:
        mem._conn.close()
    mem = HMemEngine(vsa, path)
    try:
        out = recall(mem, 'lab', eid, r, visual=True)
        assert out['visual']['status'] == 'RECONSTRUCTED'
        assert not ImageChops.difference(image, out['visual']['image']).getbbox()
        assert out['semantic'][0]['text'] == statements[0][1]
        assert out['conceptual'][0]['object'] == 'rectangle'
        assert associative_hint(out, 'lab', vsa).shape == (256,)
        assert not out['facts_verified']
    finally:
        mem._conn.close()
