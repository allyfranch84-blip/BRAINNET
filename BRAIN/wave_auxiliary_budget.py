"""Cooperative CPU-only budget for optional WAVES diagnostics, not task authority."""
from threading import Lock
from time import monotonic


def current_budget():
    try:
        from adaptive_resource_controller import current_task_budget
    except ImportError:
        return None
    return current_task_budget.get()


def resource_receipt(kernel):
    observer=getattr(kernel,'_adaptive_observer',None)
    observed=observer.latest_resource_receipt() if observer is not None else None
    # Preserve the existing observer's conservative pressure veto.
    if isinstance(observed,dict) and observed.get('state') in ('HIGH_LOAD','CRITICAL'):
        return observed
    from workspace_runtime import auxiliary_resource_receipt
    current=auxiliary_resource_receipt(kernel)
    if current['state'] in ('HIGH_LOAD','CRITICAL'):
        return current
    return observed if observed is not None else current


class WaveAuxiliaryBudget:
    def __init__(self, *, clock=monotonic, task_reader=current_budget, receipt_reader=None):
        self.clock=clock
        self.task_reader=task_reader
        self.receipt_reader=receipt_reader
        self._work=Lock()
        self._stats=Lock()
        self._counts=dict(completed=0,failed=0,busy=0,pressure=0,task_margin=0,slice=0,unavailable=0)
        self._elapsed=0.

    def session(self):
        return _Slice(self)

    def _count(self,key,elapsed=0.):
        with self._stats:
            self._counts[key]+=1
            self._elapsed+=elapsed

    def snapshot(self):
        with self._stats:
            return {'schema':'waves.auxiliary_budget.v1','counts':dict(self._counts),
                    'elapsed_ms':self._elapsed*1000,'slice_ms':30,'task_margin_ms':100,
                    'preemptive':False,'action_authorized':False}


class _Slice:
    def __init__(self,owner):
        self.owner=owner
        self.spent=0.

    def run(self,fn,*args,**kwargs):
        o=self.owner
        if self.spent>=.030:
            o._count('slice');return None
        if not o._work.acquire(blocking=False):
            o._count('busy');return None
        try:
            try:
                task=o.task_reader()
                now=o.clock()
                if task is not None and (task.cancellation_event.is_set() or task.deadline_monotonic-now<.100):
                    o._count('task_margin');return None
                receipt=o.receipt_reader() if o.receipt_reader is not None else None
                # A last known pressure state remains conservative until replaced.
                # Missing metrics permit only this small CPU diagnostic, never GPU.
                if receipt is not None and receipt.get('state') in ('HIGH_LOAD','CRITICAL'):
                    o._count('pressure');return None
            except Exception:
                o._count('unavailable');return None
            started=o.clock(); status='failed'
            try:
                value=fn(*args,**kwargs)
                status='completed'
                return value
            except Exception:
                return None
            finally:
                elapsed=max(0.,o.clock()-started)
                self.spent+=elapsed
                o._count(status,elapsed)
        finally:
            o._work.release()
