# ==============================================================================
# BRAINNET V8 - MEMÓRIA HÍBRIDA MULTI-DIMENSIONAL (H-MEM)
# Árvore Temporal (Ano->Mês->Dia->Ação) + Árvore Semântica FHRR 10.000D.
# ==============================================================================

from __future__ import annotations

import datetime
import uuid
from functools import lru_cache
from threading import RLock
from collections import OrderedDict
import json
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

BRAIN_DIR = Path(__file__).resolve().parent
if str(BRAIN_DIR) not in sys.path:
    sys.path.insert(0, str(BRAIN_DIR))

from hyperdimensional import FHRRHyperdimensionalEngine
from temporal_evidence import observe_memory
from wave_scope import attributed


@lru_cache(maxsize=1)
def _ui_projection():
    return np.random.default_rng(718).standard_normal((1024,256)).astype(np.float32)


class HMemEngine:
    """
    [H-MEM]: Impede colapso contextual diferenciando ordem cronológica de escopo semântico.
    Modo 1: Busca Sequencial (Âncora semântica expandida no tempo).
    Modo 2: Busca Intersectiva (Interseção rígida tempo x conceito).
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS ui_student_v1 (
        scope TEXT PRIMARY KEY, examples BLOB NOT NULL, weights BLOB NOT NULL
    );
    PRAGMA journal_mode = WAL;
    PRAGMA synchronous = NORMAL;

    CREATE TABLE IF NOT EXISTS hmem_nodes (
        node_id TEXT PRIMARY KEY,
        timestamp REAL NOT NULL,
        year INTEGER NOT NULL,
        month INTEGER NOT NULL,
        day INTEGER NOT NULL,
        session_id TEXT NOT NULL,
        step_idx INTEGER NOT NULL,
        concept_label TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        context_tuple TEXT NOT NULL,
        access_count INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS hmem_schemas (
        schema_id TEXT PRIMARY KEY,
        concept_label TEXT NOT NULL,
        vector_blob BLOB NOT NULL,
        payload_json TEXT NOT NULL,
        sample_count INTEGER NOT NULL,
        access_count INTEGER DEFAULT 0,
        last_updated REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_hmem_schema_concept ON hmem_schemas (concept_label);

    CREATE INDEX IF NOT EXISTS idx_hmem_time ON hmem_nodes (year, month, day, timestamp);
    CREATE INDEX IF NOT EXISTS idx_hmem_concept ON hmem_nodes (concept_label);
    """

    __slots__ = ("vsa", "db_path", "_conn", "semantic_codebook", "_conceptual_index", "_ui_memory", "_ui_lock")

    def __init__(self, vsa_engine: FHRRHyperdimensionalEngine, db_path: str = "hmem_memory.db") -> None:
        self._ui_memory=OrderedDict()
        self._ui_lock=RLock()
        self.vsa = vsa_engine
        self.db_path = str(BRAIN_DIR / db_path)
        self.semantic_codebook: OrderedDict[str, np.ndarray] = OrderedDict()
        self._conceptual_index = None
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None)
        self._conn.executescript(self.SCHEMA)
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(hmem_nodes)")}
        if "access_count" not in columns:
            with self._conn:
                self._conn.execute("ALTER TABLE hmem_nodes ADD COLUMN access_count INTEGER DEFAULT 0")

    @staticmethod
    def ui_vector(crop):
        """Frozen contrast encoder. No learned weights, OCR strings or raw image storage."""
        from PIL import Image
        if crop is None or min(crop.size)<8:return None
        small=np.asarray(crop.convert('L').resize((16,16),Image.Resampling.BOX),dtype=np.float32)
        if small.std()<6:return None
        edges=np.abs(np.diff(small,axis=0,prepend=small[:1]))+np.abs(np.diff(small,axis=1,prepend=small[:,:1]))
        edges-=edges.mean()
        if np.linalg.norm(edges)<1:return None
        return np.where(np.einsum('ij,j->i',_ui_projection(),edges.ravel())>=0,1,-1).astype(np.int8)

    def ui_recall(self,scope,crop):
        vector=self.ui_vector(crop)
        if vector is None:return ()
        with self._ui_lock:
            scores=[(float(np.dot(v,vector)/(32*max(1.,np.linalg.norm(v)))),label)
                    for label,v in self._ui_bank(scope).get('vectors',{}).items()]
        return tuple((label,round(score,3)) for score,label in sorted(scores,reverse=True) if score>=.6)

    def ui_learn(self,scope,crop,effect):
        if not scope or effect not in ('menu_expanded','search_focused'):return False
        vector=self.ui_vector(crop)
        if vector is None:return False
        with self._ui_lock:
            bank=self._ui_bank(scope)
            for label,score in self.ui_recall(scope,crop):
                if label!=effect:
                    bank['confusions'].append((label,effect,score,np.packbits(vector>0).tobytes()))
                    del bank['confusions'][:-16]
            prior=bank['vectors'].get(effect)
            bank['vectors'][effect]=vector.astype(np.float32) if prior is None else .9*prior+vector
            self._ui_memory.move_to_end(scope)
        return True

    @staticmethod
    def _scope_key(scope):
        import hashlib
        return hashlib.sha256(scope.encode('utf-8')).hexdigest()

    def _ui_bank(self,scope):
        if scope in self._ui_memory:
            cached=self._ui_memory[scope]
            # Another desktop instance can delete or replace a saved model.
            if not cached.get('persistent') or self._conn.execute(
                    'SELECT 1 FROM ui_student_v1 WHERE rowid=? AND scope=?',
                    (cached['revision'],self._scope_key(scope))).fetchone():
                self._ui_memory.move_to_end(scope)
                return cached
            del self._ui_memory[scope]
        if len(self._ui_memory)>=8:self._ui_memory.popitem(last=False)
        bank={'vectors':{},'confusions':[]}
        row=self._conn.execute('SELECT rowid,examples,weights FROM ui_student_v1 WHERE scope=?',
                               (self._scope_key(scope),)).fetchone()
        if row:
            try:
                revision,examples,weights=row
                if not isinstance(examples,bytes) or len(examples)>24*129 or len(examples)%129:raise ValueError
                classes={'menu_expanded':[],'search_focused':[]}
                for i in range(0,len(examples),129):
                    name=tuple(classes)[examples[i]]
                    bits=np.unpackbits(np.frombuffer(examples[i+1:i+129],dtype=np.uint8))
                    classes[name].append(bits.astype(np.int8)*2-1)
                    if len(classes[name])>12:raise ValueError
                if all(classes.values()):
                    if not isinstance(weights,bytes) or len(weights)!=4*16*1025:raise ValueError
                    model=np.frombuffer(weights,dtype='<f4').copy()
                    if not np.isfinite(model).all() or np.max(np.abs(model))>100:raise ValueError
                    bank['student']=(model[:-16].reshape(16,1024),model[-16:])
                bank.update(examples=classes,persistent=True,revision=revision)
            except (IndexError,TypeError,ValueError):
                bank['invalid_checkpoint']=True
        self._ui_memory[scope]=bank
        return bank

    def _save_student(self,scope,bank,*,explicit=False):
        # Fixed-size binary arrays only. Never serialize a Python object or an episode.
        samples=bank.get('examples',{})
        packed=b''.join(bytes([i])+np.packbits(x>0).tobytes()
                        for i,k in enumerate(('menu_expanded','search_focused')) for x in samples.get(k,()))
        weights=b''.join(x.astype('<f4').tobytes() for x in bank.get('student',()))
        # Use a fresh row identity even when a deleted conversation is enrolled again.
        revision=uuid.uuid4().int >> 65
        key=self._scope_key(scope)
        if explicit:
            self._conn.execute('INSERT INTO ui_student_v1(rowid,scope,examples,weights) VALUES(?,?,?,?) '
                               'ON CONFLICT(scope) DO UPDATE SET rowid=excluded.rowid, '
                               'examples=excluded.examples, weights=excluded.weights',
                               (revision,key,packed,weights))
        else:
            changed=self._conn.execute('UPDATE ui_student_v1 SET rowid=?,examples=?,weights=? '
                                       'WHERE scope=? AND rowid=?',
                                       (revision,packed,weights,key,bank['revision']))
            if not changed.rowcount:
                self._ui_memory.pop(scope,None)
                return False
        bank['revision']=revision
        return True

    def ui_persist(self,scope,enabled):
        with self._ui_lock:
            bank=self._ui_bank(scope)
            if enabled:self._save_student(scope,bank,explicit=True)
            else:self._conn.execute('DELETE FROM ui_student_v1 WHERE scope=?',(self._scope_key(scope),))
            bank['persistent']=enabled

    @staticmethod
    def _student_input(crop):
        """Encode normalized foreground contrast and reject blank or ambiguous crops."""
        if crop is None or min(crop.size)<8:return None
        from PIL import Image,ImageFilter
        im=crop.convert('L')
        im.thumbnail((96,96))
        pixels=np.asarray(im,dtype=np.float32)
        bg=np.median(np.concatenate((pixels[0],pixels[-1],pixels[:,0],pixels[:,-1])))
        contrast=np.abs(pixels-bg)
        peak=contrast.max()
        if peak<24:return None
        ys,xs=np.where(contrast>=peak*.45)
        if len(xs)<8:return None
        roi=contrast[ys.min():ys.max()+1,xs.min():xs.max()+1]
        if min(roi.shape)<5 or max(roi.shape)>2.3*min(roi.shape):return None
        # Normalize the ring independently from the length of its handle.
        h,w=roi.shape
        ink=roi>=peak*.45
        from visual_shape_candidates import _ambiguous_rows
        if _ambiguous_rows(ink):return None
        if (.8<w/h<1.25 and ink[-max(1,h//8):,-max(1,w//8):].any()
                and not ink[:max(1,h//7),-max(1,w//6):].any()
                and not ink[-max(1,h//7):,:max(1,w//6)].any()
                and ink[-1,-max(2,w//4):].any() and ink[-max(2,h//4):,-1].any()):
            top=np.flatnonzero(ink[:max(1,h//8)].any(axis=0))
            left=np.flatnonzero(ink[:,:max(1,w//8)].any(axis=1))
            cx,cy=int(round(top.mean())),int(round(left.mean()))
            if (.27*w<=cx<=.48*w and .27*h<=cy<=.48*h and
                    ink[cy,0:cx].any() and ink[cy,cx:].any() and
                    ink[:cy,cx].any() and ink[cy:,cx].any()):
                radius=max(1,min(cx,cy)//3)
                # Interior marks (e.g. + or −) are outside the search vocabulary.
                if ink[cy-radius:cy+radius+1,cx-radius:cx+radius+1].any():return None
                aligned=np.zeros((round(2.75*cy),round(2.75*cx)),dtype=roi.dtype)
                y,x=min(h,len(aligned)),min(w,aligned.shape[1])
                aligned[:y,:x]=roi[:y,:x]
                roi=aligned
        # Smooth the foreground, not just its edges. Thin strokes then survive scale changes.
        patch=Image.fromarray((roi*(255/peak)).clip(0,255).astype(np.uint8))
        patch=patch.resize((16,16),Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(.65))
        features=np.asarray(patch,dtype=np.float32)
        if features.std()<15:return None
        features-=features.mean()
        return np.where(np.einsum('ij,j->i',_ui_projection(),features.ravel())>=0,1,-1).astype(np.int8)

    def ui_propose(self,scope,target,crop,icon):
        """Temporary teacher region paired with the enclosing accessible control."""
        if not scope:return
        vector=self.ui_vector(crop)
        region=self._student_input(icon)
        if vector is None or region is None:return
        with self._ui_lock:
            pending=self._ui_bank(scope).setdefault('teacher',OrderedDict())
            pending[target]=(time.monotonic(),vector,region)
            pending.move_to_end(target)
            if len(pending)>16:pending.popitem(last=False)

    @staticmethod
    def _student_vote(bank,vector):
        if vector is None or 'student' not in bank:return None
        w,v=bank['student']
        hidden=np.tanh(np.einsum('ij,j->i',w,vector)/32.)
        score=float(v@hidden)
        if abs(score)<.5:return None
        label='menu_expanded' if score>0 else 'search_focused'
        # Abstain when a competing verified function has an equally close example.
        scores={k:max(np.mean(vector==x) for x in xs) for k,xs in bank['examples'].items()}
        if scores[label]<.78 or scores[label]-max(v for k,v in scores.items() if k!=label)<.06:return None
        return label

    def ui_student(self,scope,crop):
        with self._ui_lock:
            if 'student' not in self._ui_bank(scope):return None
        vector=self._student_input(crop)
        with self._ui_lock:return self._student_vote(self._ui_bank(scope),vector)

    def ui_forecast(self,scope,crop):
        """Only report agreement between reviewed 1024-bit exemplars and the student."""
        with self._ui_lock:
            bank=self._ui_bank(scope)
            if 'student' not in bank:return None
            x=self._student_input(crop)
            vote=self._student_vote(bank,x)
            if not vote:return None
            scores={}
            for label,items in bank['examples'].items():
                prototype=np.sum(items,axis=0,dtype=np.float32)
                scores[label]=float(prototype@x)/(32*max(1.,float(np.linalg.norm(prototype))))
            other=max(v for k,v in scores.items() if k!=vote)
            return vote if scores[vote]>=.55 and scores[vote]-other>=.15 else None

    def ui_policy(self,scope):
        """Require prequential evidence before relying on a compact prediction."""
        with self._ui_lock:
            scores=self._ui_bank(scope).get('scores',[])
            eligible=[]
            for i,name in enumerate(('memory','student')):
                results=[row[i] for row in scores if row[i] is not None]
                if (len(scores)>=6 and all(row[i] for row in scores[-6:])
                        and len({row[4] for row in scores[-6:]})==2):
                    eligible.append((sum(results)/len(results),-sum(row[i+2] for row in scores),name))
            return max(eligible)[2] if eligible else None

    def ui_review(self,scope,crop,effect,target):
        """Caller checked UIA, timing and a matched no-click control. Score before updating."""
        if not scope or effect not in ('menu_expanded','search_focused'):return False
        x=self._student_input(crop)
        if x is None:return False
        with self._ui_lock:
            bank=self._ui_bank(scope)
            start=time.perf_counter_ns()
            votes=self.ui_recall(scope,crop)
            mid=time.perf_counter_ns()
            guess=self.ui_student(scope,crop)
            end=time.perf_counter_ns()
            scores=bank.setdefault('scores',[])
            scores.append((votes[0][0]==effect if len(votes)==1 else None,
                           guess==effect if guess else None,mid-start,end-mid,effect))
            del scores[:-32]
            classes=bank.setdefault('examples',{'menu_expanded':[],'search_focused':[]})
            examples=classes[effect]
            examples.append(x)
            proposal=bank.get('teacher',{}).pop(target,None)
            if proposal:
                at,control,icon=proposal
                if 0<=time.monotonic()-at<=20 and np.mean(control==self.ui_vector(crop))>=.90:
                    examples.append(icon)
            del examples[:-12]
            if not all(classes.values()):
                if bank.get('persistent'):self._save_student(scope,bank)
                return False
            if 'student' not in bank:
                rng=np.random.default_rng(37)
                bank['student']=(rng.normal(0,.25,(16,1024)).astype(np.float32),np.zeros(16,np.float32))
            w,v=bank['student']
            # Bounded balanced replay, one hidden layer, both weight matrices updated.
            for _ in range(4):
                for label,items in classes.items():
                    batch=np.asarray(items,dtype=np.float32)/32.
                    h=np.tanh(np.einsum('ij,kj->ik',batch,w))
                    err=(1 if label=='menu_expanded' else -1)-np.tanh(h@v)
                    delta=err[:,None]*(1-h*h)*v
                    w+=.25*np.einsum('ik,ij->kj',delta,batch)/len(items)
                    v+=.25*(err@h)/len(items)
            if bank.get('persistent'):return self._save_student(scope,bank)
            return True

    def forget_ui(self,scope):
        with self._ui_lock:
            self._conn.execute('DELETE FROM ui_student_v1 WHERE scope=?',(self._scope_key(scope),))
            self._ui_memory.pop(scope,None)

    @property
    def conceptual_index(self):
        """Additional indexed abstractions in this H-MEM, not a new database."""
        if self._conceptual_index is None:
            from moac_conceptual_memory import ConceptualIndex
            self._conceptual_index = ConceptualIndex(self.db_path)
        return self._conceptual_index

    def recall_concept(self, scope, value, *, role, limit=16, source_kind=None):
        """Read attributed proposals from this H-MEM's existing conceptual index."""
        from moac_conceptual_memory import ConceptualIndex
        return ConceptualIndex(self.db_path, read_only=True).recall_evidenced(
            scope, value, role=role, limit=limit, source_kind=source_kind)

    def index_episode_proposal(self, episode_id, proposal, *, excerpt,
                               subject_label, object_label):
        """Explicit trusted-host admission of a scoped P61 proposal.

        The host supplies contextual IDs and evidence; this method does not
        resolve identity, capture content, verify facts or authorize effects.
        The episode must already exist. No new schema or episode is created.
        """
        from abstract_understanding import Proposal
        from moac_conceptual_memory import normalized, PUBLIC_SCOPE

        if not isinstance(proposal, Proposal):
            raise ValueError("INVALID_PROPOSAL")
        relation, origin = proposal.relation, proposal.origin
        scope = relation.scope
        if scope == PUBLIC_SCOPE:
            raise ValueError("PRIVATE_EPISODE_SCOPE_REQUIRED")
        for value in (relation.subject, relation.object):
            if not value or normalized(value) != value:
                raise ValueError("CONTEXTUAL_ID_NOT_NORMALIZED")
        for label in (subject_label, object_label):
            if (not isinstance(label, str) or not label.strip()
                    or len(label) > 256 or any(ord(c) < 32 for c in label)):
                raise ValueError("INVALID_CONCEPT_LABEL")
        if (not isinstance(excerpt, str) or not excerpt.strip()
                or len(excerpt) > 4096):
            raise ValueError("INVALID_EPISODE_EXCERPT")
        episode = self.get_episodic_node(episode_id)
        if not episode or episode["session_id"] != scope:
            raise ValueError("EPISODE_UNAVAILABLE")
        roles = {
            "subject": relation.subject, "predicate": relation.predicate,
            "object": relation.object,
            "polarity": "negative" if relation.negative else "positive",
            "modality": origin.modality, "evidence_ref": origin.evidence_id,
            "episode": episode_id, "subject_label": subject_label,
            "object_label": object_label,
        }
        receipt = self.conceptual_index.ingest(
            scope, kind="document", reference="episode:" + episode_id,
            label="H-MEM episode proposal", text=excerpt,
            proposals=[{"kind": "relation", "roles": roles, "gloss": "",
                        "start": 0, "end": len(excerpt)}])
        return {**receipt, "scope": scope, "episode_id": episode_id,
                "identity_verified": False, "facts_verified": False,
                "execution_authorized": False}

    def recall_episode_concepts(self, scope, value, *, role, limit=16):
        """Recall linked proposals; fail closed on absent/wrong-scope episodes.

        Exact labels may yield several contextual IDs. No ranking or automatic
        sense selection. Query truncation is retained; ordinary documents are
        excluded from this view, not from the existing recall_concept API.
        """
        from moac_conceptual_memory import PUBLIC_SCOPE
        if scope == PUBLIC_SCOPE:
            raise ValueError("PRIVATE_EPISODE_SCOPE_REQUIRED")
        if role not in ("subject", "object", "subject_label", "object_label",
                        "episode"):
            raise ValueError("INVALID_EPISODE_ROLE")
        result = self.recall_concept(scope, value, role=role, limit=limit,
                                     source_kind="document")
        candidates = []
        for row in result["candidates"]:
            episode_id = row["roles"].get("episode")
            if not isinstance(episode_id, str) or row["reference"] != "episode:" + episode_id:
                continue
            episode = self.get_episodic_node(episode_id)
            if not episode or episode["session_id"] != scope:
                raise ValueError("EPISODE_UNAVAILABLE")
            candidates.append(row)
        return {**result, "candidates": candidates,
                "status": "TRUNCATED" if result["truncated"] else
                          ("CANDIDATES" if candidates else "NO_MATCH")}

    def reconstruct_episode(self, scope, cues, *, limit=16, render_visual=False):
        """Explicit host read: recover evidence views, optionally render a stored controlled scene."""
        from episode_reconstruction import recover_episode
        return recover_episode(self, scope, cues, limit=limit, include_views=True,
                               render_visual=render_visual)

    def reconstruct_shared_episode(self, scope, cues, *, pdag=None, skill_concept=None,
                                   limit=8, render_visual=False):
        """Explicit host read of related MOAC units and nominated P-DAG references."""
        from shared_episode_recall import recall_shared_episode
        return recall_shared_episode(self, scope, cues, pdag=pdag, skill_concept=skill_concept,
                                     limit=limit, render_visual=render_visual)

    def wave_derivatives(self, catalog, *, scope_allowed):
        """Explicit host adapter for source-validated persistent representations."""
        from wave_source_memory import SourceWaveMemory
        return SourceWaveMemory(self.db_path, self.vsa, catalog, scope_allowed=scope_allowed)

    @observe_memory("hmem_record", result_kind="record")
    @attributed('hmem')
    def record_episodic_node(
        self,
        concept: str,
        payload: Dict[str, Any],
        context_tuple: str,
        session_id: str = "default_session",
        step_idx: int = 1
    ) -> str:
        now = time.time()
        dt = datetime.datetime.fromtimestamp(now)
        node_id = f"HND_{int(now * 1000)}{uuid.uuid4().int:039d}_{step_idx}"

        # Ancoragem Semântica em C^10.000
        if concept not in self.semantic_codebook:
            if len(self.semantic_codebook) >= 1000:
                self.semantic_codebook.popitem(last=False)
            self.semantic_codebook[concept] = self.vsa.generate_vector(concept)
        self.semantic_codebook.move_to_end(concept)

        payload_str = json.dumps(payload, ensure_ascii=False)

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO hmem_nodes 
                (node_id, timestamp, year, month, day, session_id, step_idx, concept_label, payload_json, context_tuple)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (node_id, now, dt.year, dt.month, dt.day, session_id, step_idx, concept, payload_str, context_tuple)
            )

        return node_id

    @observe_memory("hmem_recall", result_kind="recall")
    @attributed('hmem')
    def get_episodic_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve one stored episode by its exact identifier."""
        if not isinstance(node_id, str) or not node_id or len(node_id) > 128:
            raise ValueError('invalid node id')
        row = self._conn.execute(
            'SELECT node_id, timestamp, session_id, concept_label, payload_json, context_tuple '
            'FROM hmem_nodes WHERE node_id = ?', (node_id,)).fetchone()
        if not row:
            return None
        return {'node_id': row[0], 'timestamp': row[1], 'session_id': row[2],
                'concept': row[3], 'payload': json.loads(row[4]), 'context': row[5]}

    @attributed('hmem')
    def preserve_episodes_to_schema(self, concept: str, keep_last: int = 3) -> int:
        """Experimental consolidation: stores source IDs and never removes episodes."""
        import uuid
        rows = self._conn.execute(
            'SELECT node_id, payload_json, context_tuple FROM hmem_nodes WHERE concept_label = ? ORDER BY timestamp DESC',
            (concept,)).fetchall()[keep_last:]
        vectors, sources = [], []
        for node_id, payload_json, context in rows:
            try:
                payload = json.loads(payload_json)
                vectors.append(self.vsa.text_to_hypervector(json.dumps(payload, ensure_ascii=False, sort_keys=True)))
                sources.append({'node_id': node_id, 'context': context})
            except (ValueError, TypeError):
                continue
        if not vectors: return 0
        summary = json.dumps({'concept': concept, 'sources': sources, 'strategy': 'preserve-v1'}, ensure_ascii=False)
        self._conn.execute(
            'INSERT INTO hmem_schemas (schema_id, concept_label, vector_blob, payload_json, sample_count, last_updated) VALUES (?, ?, ?, ?, ?, ?)',
            ('SCH_' + uuid.uuid4().hex, concept, self.vsa.bundle(vectors).tobytes(), summary, len(sources), time.time()))
        return len(sources)

    def compress_episodes_to_schema(self, concept: str, keep_last: int = 3) -> int:
        """Legacy destructive compression is deferred; use explicit preserved sources."""
        import warnings
        warnings.warn("Destructive H-MEM compression disabled; no episodes removed.",
                      RuntimeWarning, stacklevel=2)
        return 0

    @observe_memory("hmem_recall", result_kind="recall")
    @attributed('hmem')
    def query_mode_1_sequential(self, concept_anchor: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Busca Semântica Ancorada seguida de Expansão Temporal."""
        if concept_anchor == "background_observer":
            cursor = self._conn.execute(
                "SELECT node_id, timestamp, concept_label, payload_json, context_tuple "
                "FROM hmem_nodes WHERE context_tuple = ? ORDER BY timestamp DESC, rowid DESC LIMIT ?",
                (concept_anchor, limit),
            )
            results = [{"node_id": r[0], "timestamp": r[1], "concept": r[2],
                        "payload": json.loads(r[3]), "context": r[4]}
                       for r in reversed(cursor.fetchall())]
            if results:
                with self._conn:
                    self._conn.executemany(
                        "UPDATE hmem_nodes SET access_count = access_count + 1 WHERE node_id = ?",
                        [(r["node_id"],) for r in results]
                    )
            return results
        # 1. Busca exata ou parcial (LIKE) primeiro no SQLite
        try:
            with self._conn:
                cursor = self._conn.execute(
                    "SELECT DISTINCT concept_label FROM hmem_nodes WHERE concept_label LIKE ? LIMIT 1",
                    (f"%{concept_anchor}%",)
                )
                row = cursor.fetchone()
                if row:
                    melhor_conceito = row[0]
                else:
                    # Se não achou no nodes, tenta nos schemas
                    cursor = self._conn.execute(
                        "SELECT DISTINCT concept_label FROM hmem_schemas WHERE concept_label LIKE ? LIMIT 1",
                        (f"%{concept_anchor}%",)
                    )
                    row = cursor.fetchone()
                    if row:
                        melhor_conceito = row[0]
                    else:
                        melhor_conceito = concept_anchor
        except Exception:
            melhor_conceito = concept_anchor

        # 2. Fallback: similaridade semântica na RAM (se a busca por texto não achar nada)
        if melhor_conceito == concept_anchor and self.semantic_codebook:
            v_target = self.vsa.generate_vector(concept_anchor)
            maior_sim = -1.0
            for c, v in self.semantic_codebook.items():
                sim = self.vsa.similarity(v_target, v)
                if sim > maior_sim:
                    maior_sim = sim
                    melhor_conceito = c

        cursor = self._conn.execute(
            "SELECT node_id, timestamp, concept_label, payload_json, context_tuple "
            "FROM hmem_nodes WHERE concept_label = ? ORDER BY timestamp DESC LIMIT ?",
            (melhor_conceito, limit)
        )
        rows = cursor.fetchall()

        if not rows:
            cursor = self._conn.execute(
                "SELECT schema_id, last_updated, concept_label, payload_json "
                "FROM hmem_schemas WHERE concept_label LIKE ?",
                (f"%{melhor_conceito}%",)
            )
            schema_rows = cursor.fetchall()
            results = [
                {"node_id": r[0], "timestamp": r[1], "concept": r[2],
                 "payload": json.loads(r[3]), "context": "SCHEMA_IDEAL"}
                for r in schema_rows
            ]
            if results:
                with self._conn:
                    self._conn.executemany(
                        "UPDATE hmem_schemas SET access_count = access_count + 1 WHERE schema_id = ?",
                        [(r["node_id"],) for r in results]
                    )
            return results

        results = [
            {"node_id": r[0], "timestamp": r[1], "concept": r[2],
             "payload": json.loads(r[3]), "context": r[4]}
            for r in rows
        ]
        if results:
            with self._conn:
                self._conn.executemany(
                    "UPDATE hmem_nodes SET access_count = access_count + 1 WHERE node_id = ?",
                    [(r["node_id"],) for r in results]
                )
        return results

    @observe_memory("hmem_recall", result_kind="recall")
    @attributed('hmem')
    def query_mode_2_intersective(self, concept: str, days_ago: int = 0, limit: int = 5) -> List[Dict[str, Any]]:
        """Interseção Rígida: Filtra simultaneamente tempo exato e conceito."""
        dt_target = datetime.datetime.now() - datetime.timedelta(days=days_ago)

        cursor = self._conn.execute(
            """
            SELECT node_id, timestamp, concept_label, payload_json, context_tuple
            FROM hmem_nodes
            WHERE year = ? AND month = ? AND day = ? AND concept_label LIKE ?
            ORDER BY timestamp ASC LIMIT ?
            """,
            (dt_target.year, dt_target.month, dt_target.day, f"%{concept}%", limit)
        )
        rows = cursor.fetchall()
        results = [
            {"node_id": r[0], "timestamp": r[1], "concept": r[2], "payload": json.loads(r[3]), "context": r[4]}
            for r in rows
        ]

        # Atualiza o access_count para memórias acessadas
        if results:
            with self._conn:
                self._conn.executemany(
                    "UPDATE hmem_nodes SET access_count = access_count + 1 WHERE node_id = ?",
                    [(r["node_id"],) for r in results]
                )

        return results
