"""Bounded derived index for structured snapshots; never grants authority."""
from collections import OrderedDict
from dataclasses import dataclass
import numpy as np
import time
from wave_scope import indexed_task

@dataclass(frozen=True)
class IndexedSnapshot:
    task_id: str
    snapshot_id: str
    timestamp: float
    source: str
    valid_until: float
    verification_status: str
    fields: dict
    schema_version: int = 1
    representation_version: int = 1

class SituationFHRRIndex:
    def __init__(self, engine, *, max_bytes=1048576, clock=time.time, present_reader=None):
        if max_bytes <= 0: raise ValueError('invalid index budget')
        self.engine=engine;self.max_bytes=max_bytes;self.clock=clock;self._items=OrderedDict()
        self.present_reader=present_reader;self._present_anchors={}

    @staticmethod
    def _text(fields):
        names=('objective','intent','application','window','target','state','context','verified_result')
        return ' '.join(f'{k} {fields[k]}' for k in names if isinstance(fields.get(k),str) and fields[k])

    def put(self, record):
        if not isinstance(record,IndexedSnapshot) or record.schema_version != 1 or record.representation_version != 1:
            raise ValueError('unsupported representation')
        if not record.task_id or not record.snapshot_id or not record.source or record.valid_until <= record.timestamp:
            raise ValueError('invalid provenance')
        if not record.timestamp <= self.clock() < record.valid_until:
            raise ValueError('snapshot not currently valid')
        text=self._text(record.fields)
        if not text: raise ValueError('empty index text')
        with indexed_task(record.task_id):
            vector=np.asarray(self.engine.text_to_hypervector(text),dtype=np.complex64)
        if vector.shape != (self.engine.dim,) or not np.isfinite(vector).all() or vector.nbytes > self.max_bytes:
            raise ValueError('invalid or oversized vector')
        import copy
        key=(record.task_id,record.snapshot_id)
        self._items.pop(key,None)
        self._present_anchors.pop(key,None)
        while self._items and sum(v.nbytes for _,v in self._items.values())+vector.nbytes>self.max_bytes:
            removed,_=self._items.popitem(last=False)
            self._present_anchors.pop(removed,None)
        self._items[key]=(copy.deepcopy(record),vector.copy())
        if self.present_reader is not None:
            try:
                monitor=self.engine.wave_monitor
                anchor=monitor.auxiliary.session().run(monitor.present_recall.capture,self.present_reader,record.task_id)
                if anchor is not None and len(self._present_anchors)<64:
                    self._present_anchors[key]=anchor
            except Exception:
                pass

    def search(self, task_id, text, *, exact_snapshot_id=None, limit=5):
        if limit <= 0: return []
        import copy
        now=self.clock(); valid=[(r,v) for r,v in self._items.values() if r.task_id==task_id and r.timestamp<=now<r.valid_until and r.schema_version==1 and r.representation_version==1 and v.shape==(self.engine.dim,) and np.isfinite(v).all()]
        # Capture before encoding the query. Shadow failure never enters exact fallback.
        shadow=None; context=None; attention=None; parts=None
        auxiliary=getattr(getattr(self.engine,'wave_monitor',None),'auxiliary',None)
        run=auxiliary.session().run if auxiliary is not None else lambda fn,*a,**kw:fn(*a,**kw)
        try:
            monitor=getattr(self.engine,'wave_monitor',None)
            if monitor is not None:
                shadow=monitor.shadow_recall
                context=run(shadow.capture, monitor.scoped,len(valid),task_id=task_id)
        except Exception:
            pass
        try:
            monitor=getattr(self.engine,'wave_monitor',None)
            if monitor is not None:
                attention=monitor.attention
                parts=run(attention.capture, monitor.scoped,task_id,len(valid))
        except Exception:
            pass
        try:
            with indexed_task(task_id):
                query=np.asarray(self.engine.text_to_hypervector(text),dtype=np.complex64)
            if query.shape!=(self.engine.dim,) or not np.isfinite(query).all(): raise ValueError('invalid query')
            ranked=sorted(((float(self.engine.similarity(query,v)),r) for r,v in valid),key=lambda x:x[0],reverse=True)
            if not all(np.isfinite(score) for score,_ in ranked): raise ValueError('invalid similarity')
            if self.present_reader is not None:
                try:
                    monitor=self.engine.wave_monitor
                    run(monitor.present_recall.compare,self.present_reader,task_id,self.engine,
                        [score for score,_ in ranked],
                        [self._present_anchors.get((r.task_id,r.snapshot_id)) for _,r in ranked])
                except Exception:
                    pass
            if context is not None and shadow is not None:
                try:
                    by_record={id(r):v for r,v in valid}
                    run(shadow.compare, [score for score,_ in ranked],[by_record[id(r)] for _,r in ranked],context)
                except Exception:
                    pass
            if parts and attention is not None:
                try:
                    by_record={id(r):v for r,v in valid}
                    ref=next((i for i,(_,r) in enumerate(ranked) if exact_snapshot_id and r.snapshot_id==exact_snapshot_id),None)
                    run(attention.compare, [score for score,_ in ranked],[by_record[id(r)] for _,r in ranked],query,parts,reference_index=ref)
                except Exception:
                    pass
            try:
                monitor=getattr(self.engine,'wave_monitor',None)
                if monitor is not None:
                    by_record={id(r):v for r,v in valid}
                    ref=next((i for i,(_,r) in enumerate(ranked) if exact_snapshot_id and r.snapshot_id==exact_snapshot_id),None)
                    run(monitor.reconstruction.compare, query,[by_record[id(r)] for _,r in ranked],context=context,reference_index=ref)
            except Exception:
                pass
            try:
                monitor=getattr(self.engine,'wave_monitor',None)
                if monitor is not None:
                    run(monitor.compression.compare, query,[v for _,v in valid],self.engine.similarity)
            except Exception:
                pass
            return [{'snapshot':copy.deepcopy(r),'similarity':score,'match':'associative'} for score,r in ranked[:limit]]
        except Exception:
            return [{'snapshot':copy.deepcopy(r),'similarity':None,'match':'exact'} for r,_ in valid if exact_snapshot_id and r.snapshot_id==exact_snapshot_id][:limit]
