"""Transient FHRR relation index. Exact proposals remain authoritative.
No cleanup registration, persistence, factual inference or action authority.
"""
from time import perf_counter
import numpy as np
from visual_relations import compile_relation_map


def _noop():
    pass


class VisualRelationIndex:
    """Reuse the caller's FHRR engine; no second engine or durable store."""
    def __init__(self, graph, engine, *, check=_noop):
        if (not isinstance(graph, dict) or graph.get('kind') != 'relation_map'
                or graph.get('provenance') != 'MODEL_GENERATED'
                or graph.get('facts_verified') is not False
                or graph.get('conceptual_fidelity_verified') is not False):
            raise ValueError('INVALID_VISUAL_GRAPH_PROVENANCE')
        edges = graph.get('edges')
        if not isinstance(edges, list) or not 1 <= len(edges) <= 8:
            raise ValueError('INVALID_VISUAL_GRAPH_EDGES')
        if any(not isinstance(e, dict) or e.get('status') != 'UNVERIFIED'
               or not {'subject', 'predicate', 'object'} <= e.keys() for e in edges):
            raise ValueError('INVALID_VISUAL_GRAPH_EDGE')
        _, canonical = compile_relation_map({'type': 'relation_map', 'title': graph.get('title'),
            'nodes': graph.get('nodes'), 'relations': [{k:e[k] for k in ('subject','predicate','object')} for e in edges]})
        self.labels = {n['id']: n['label'] for n in canonical['nodes']}
        self.edges = frozenset((e['subject'],e['predicate'],e['object']) for e in canonical['edges'])
        self.dim = getattr(engine, 'dim', None)
        if type(self.dim) is not int or not 128 <= self.dim <= 16384:
            raise ValueError('INVALID_VISUAL_FHRR_DIMENSION')
        self.check = check
        self._vectors = {}
        self._engine = engine
        # Namespace and independent role/filler seeds preserve direction even
        # though the scalar binding operation itself is commutative.
        self.ids = sorted(self.labels)
        self.objects = np.stack([self._vector('object', self.labels[i]) for i in self.ids])
        terms = []
        for a,p,b in sorted(self.edges):
            check()
            terms.append(self._key(a,p) * self._vector('object',self.labels[b]))
        self.bundle = self._validate_vector(engine.bundle(terms))
        check()

    def _validate_vector(self, value):
        v = np.asarray(value, dtype=np.complex64)
        if v.shape != (self.dim,) or not np.isfinite(v).all() or not np.allclose(np.abs(v),1,atol=1e-4):
            raise ValueError('INVALID_VISUAL_FHRR_VECTOR')
        return v

    def _vector(self, role, value):
        self.check()
        key = (role, value.casefold())
        if key not in self._vectors:
            self._vectors[key] = self._validate_vector(self._engine.generate_vector('visual-r3a:'+role+':'+key[1]))
        return self._vectors[key]

    def _key(self, subject, predicate):
        return self._vector('subject',self.labels[subject]) * self._vector('predicate',predicate)

    def query(self, subject, predicate, *, limit=4):
        """Rank candidates, then check exact incidence; never return a false edge."""
        self.check()
        if (type(limit) is not int or not 1 <= limit <= 12 or not isinstance(subject,str) or subject not in self.labels or not isinstance(predicate,str)
                or not predicate.strip() or len(predicate)>22 or any(ord(c)<32 for c in predicate)):
            raise ValueError('INVALID_VISUAL_FHRR_QUERY')
        target = self.bundle * np.conj(self._key(subject,predicate))
        scores = np.real(self.objects.conj() @ target) / self.dim
        if not np.isfinite(scores).all():
            raise ValueError('INVALID_VISUAL_FHRR_SCORE')
        ranking = sorted(zip(self.ids, map(float,scores)), key=lambda p:(-p[1],p[0]))
        # Scores are retrieval hints, not calibrated confidence. Exact graph
        # membership is necessary even if the highest score appears convincing.
        accepted = [i for i,_ in ranking[:limit] if (subject,predicate,i) in self.edges]
        self.check()
        return {'ranking':ranking[:limit],'accepted':accepted,'facts_verified':False}


def audit_visual_relations(graph, engine, *, check=_noop):
    started=perf_counter()
    index=VisualRelationIndex(graph,engine,check=check)
    keys=sorted({(a,p) for a,p,_ in index.edges})
    recovered=top_hits=0
    for a,p in keys:
        result=index.query(a,p)
        recovered+=len(result['accepted'])
        top_hits+=int(result['ranking'][0][0] in result['accepted'])
    # Deliberately unknown predicate: no candidate may pass exact membership.
    missing='r3a:absent'
    while any(p==missing for _,p,_ in index.edges):
        missing+='x'
    negative=index.query(index.ids[0],missing)
    check()
    return {'schema':'brainnet.visual.fhrr.v1','status':'ENCODED',
            'dimension':index.dim,'bundle_payload_bytes':index.bundle.nbytes,
            'relations':len(index.edges),'queries':len(keys),'exact_recovered':recovered,
            'top1_exact_hits':top_hits,'candidate_limit':4,'absent_query_rejected':not negative['accepted'],
            'elapsed_ms':round((perf_counter()-started)*1000,3),
            'facts_verified':False,'memory_written':False,'action_authorized':False}
