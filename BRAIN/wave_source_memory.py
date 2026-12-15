"""Explicit, source-validated derived FHRR packets; original HMEM stays authoritative."""
from contextlib import closing
from pathlib import Path
import sqlite3
import json
import numpy as np
from wave_adaptive_codec import fidelity

CODEC = 'relation-excerpt-v1'


def read_unit(path, scope, unit_id):
    """Validate one immutable MOAC relation and its source in a read transaction."""
    from moac_conceptual_memory import _scope, _sha, _json, _unit, _source_text
    _scope(scope)
    if not isinstance(unit_id,str) or len(unit_id)!=64 or any(c not in '0123456789abcdef' for c in unit_id):
        raise ValueError('INVALID_UNIT_ID')
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as con:
        con.execute('PRAGMA query_only=ON')
        con.execute('BEGIN')
        row=con.execute('''SELECT u.source_id,u.kind,u.roles,u.gloss,u.start,u.end,
                   s.kind,s.reference,s.digest,s.chars,s.raw_bytes,
                   CASE WHEN length(s.compressed)<=131072 THEN s.compressed END
                   FROM hmem_concept_units u JOIN hmem_concept_sources s
                   ON u.scope=s.scope AND u.source_id=s.source_id WHERE u.scope=? AND u.unit_id=?''',
                   (scope,unit_id)).fetchone()
        if row is None:
            raise KeyError('SOURCE_UNIT_UNAVAILABLE')
        sid,kind,roles,gloss,start,end,source_kind,reference,digest,chars,nbytes,data=row
        if kind!='relation' or source_kind not in ('public','document','code','fiction'):
            raise ValueError('UNSUPPORTED_UNIT')
        text=_source_text(data,digest,chars,nbytes)
        unit=_unit(dict(kind=kind,roles=json.loads(roles),gloss=gloss,start=start,end=end),text)
        if sid!=_sha(_json([source_kind,reference,digest])) or unit_id!=_sha(_json([sid,unit])):
            raise ValueError('SOURCE_IDENTITY_MISMATCH')
        roles=unit['roles']
        if reference.startswith('episode:') or 'episode' in roles:
            ep=roles.get('episode')
            if not isinstance(ep,str) or reference!='episode:'+ep or not con.execute(
                'SELECT 1 FROM hmem_nodes WHERE node_id=? AND session_id=?',(ep,scope)).fetchone():
                raise ValueError('EPISODE_UNAVAILABLE')
        excerpt=text[start:end]
        if len(excerpt)>4096:
            raise ValueError('EXCERPT_LIMIT')
        return {'source_id':sid,'unit_id':unit_id,'source_kind':source_kind,'roles':roles,'excerpt':excerpt}


class SourceWaveMemory:
    """Host-only adapter; scope authorization callback is mandatory.

    A packet is a derived representation, not evidence or a replacement source.
    A source may change between the separate SQLite and catalog transactions.
    """
    def __init__(self, source_path, engine, catalog, *, scope_allowed):
        if not callable(scope_allowed) or type(engine.dim) is not int or not 2<=engine.dim<=16384:
            raise ValueError('INVALID_SOURCE_ADAPTER')
        self.path=Path(source_path)
        self.engine=engine
        self.catalog=catalog
        self.scope_allowed=scope_allowed
        self.dim=engine.dim

    def _read(self,scope,unit_id):
        if self.scope_allowed(scope) is not True:
            raise PermissionError('SCOPE_UNAVAILABLE')
        return read_unit(self.path,scope,unit_id)

    def _reference(self,unit_id):
        return f'moac:{CODEC}:{self.dim}:{unit_id}'

    def _vectors(self,unit):
        e=self.engine
        if e.dim!=self.dim:
            raise ValueError('DIMENSION_CHANGED')
        terms=[e.bind(e.generate_vector('waves:role:'+role),e.generate_vector('waves:value:'+value))
               for role,value in sorted(unit['roles'].items())]
        a=np.stack([e.bundle(terms),e.text_to_hypervector(unit['excerpt'])]).astype(np.complex64)
        if a.shape!=(2,self.dim) or not np.isfinite(a).all():
            raise ValueError('INVALID_DERIVATIVE')
        return a

    def admit(self,scope,unit_id,*,allow_lossy=False,phase8=False):
        if type(phase8) is not bool or (phase8 and allow_lossy is not True):
            raise ValueError('INVALID_POLICY')
        unit=self._read(scope,unit_id)
        values=self._vectors(unit)
        if self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED')
        policy={'allow_lossy':allow_lossy}
        if phase8:policy['phase8']=True
        receipt=self.catalog.put(scope,self._reference(unit_id),unit['roles']['subject'],values,**policy)
        if self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED')
        return {**receipt,'unit_id':unit_id,'source_id':unit['source_id'],'representation':CODEC,
                'facts_verified':False,'action_authorized':False}

    def get(self,scope,unit_id):
        unit=self._read(scope,unit_id)
        a=self.catalog.get(scope,self._reference(unit_id),verify=True)
        if a.shape!=(2,self.dim) or self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED_OR_INVALID_PACKET')
        return a

    def get_for_scoring(self,scope,unit_id):
        unit=self._read(scope,unit_id)
        codec,a=self.catalog.get_for_scoring(scope,self._reference(unit_id))
        if a.shape!=(2,self.dim) or self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED_OR_INVALID_PACKET')
        return codec,a

    def regenerate_from_source(self,scope,unit_id):
        """Regenerate full precision with the current encoder, not inverse
        quantization. Require an admitted, intact, source-bound packet.
        No writeback, no guaranteed equivalence across encoder revisions.
        """
        unit=self._read(scope,unit_id)
        self.get(scope,unit_id)
        values=self._vectors(unit)
        if self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED')
        return values

    def search(self,scope,*,roles=None,text=None,limit=5,max_candidates=32,seconds=2.,batch_probe=None,quantized=True,check_active=None):
        """Bounded associative search; prefer direct Phase8 scoring when admitted.
        Legacy packets and explicit batch probes retain the decoded path.
        No automatic admission or promotion to operational MOAC evidence.
        """
        from wave_associative_search import search
        return search(self,scope,roles=roles,text=text,limit=limit,max_candidates=max_candidates,seconds=seconds,batch_probe=batch_probe,quantized=quantized,check_active=check_active)

    def compare_source(self,scope,unit_id):
        unit=self._read(scope,unit_id)
        original=self._vectors(unit)
        rebuilt=self.get(scope,unit_id)
        if self._read(scope,unit_id)!=unit:
            raise ValueError('SOURCE_CHANGED')
        err,cos=fidelity(original,rebuilt)
        return {'status':'EXPERIMENTAL','max_relative_error':err,'min_cosine':cos,
                'facts_verified':False,'action_authorized':False}
