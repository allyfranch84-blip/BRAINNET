"""Bounded CPU batch and optional GPU shadow scoring, never a decision authority."""
from time import monotonic, perf_counter
from threading import Lock
import numpy as np

MAX_ROWS = 8
MAX_DIM = 16384
RESERVE_BYTES = 512 * 1024**2


def normalized_batch(queries, rows):
    q = np.asarray(queries, dtype=np.complex128)
    a = np.asarray(rows, dtype=np.complex128)
    if (q.ndim != 2 or not 1 <= q.shape[0] <= 2 or not 1 <= q.shape[1] <= MAX_DIM
            or a.ndim != 3 or not 1 <= len(a) <= MAX_ROWS or a.shape[1:] != q.shape
            or not np.isfinite(q).all() or not np.isfinite(a).all()):
        raise ValueError('INVALID_BATCH')
    nq, na = np.linalg.norm(q, axis=-1), np.linalg.norm(a, axis=-1)
    if not np.isfinite(nq).all() or not np.isfinite(na).all() or np.any(nq <= 0) or np.any(na <= 0):
        raise ValueError('INVALID_BATCH_NORM')
    return q/nq[:,None], a/na[:,:,None]


def cpu_scores(q, a):
    return np.clip(np.einsum('cd,ncd->nc', q.conj(), a).real, -1, 1)


def gpu_admission(sample, decision, required_bytes, *, now):
    """Decision-only gate; sample must come from the leased device, not an estimate."""
    if not isinstance(sample,dict) or not isinstance(decision,dict):
        return 'UNVERIFIED_RESOURCES'
    t,free,busy = (sample.get(k) for k in ('observed_at','free_bytes','active_inferences'))
    if (type(t) not in (int,float) or not np.isfinite(t) or not 0 <= now-t <= 2
            or type(free) is not int or free < 0 or type(busy) is not int or busy < 0
            or sample.get('exclusive_lease') is not True):
        return 'UNVERIFIED_RESOURCES'
    if (decision.get('state') not in ('IDLE','NORMAL','FOCUSED') or decision.get('sample_stale') is not False
            or decision.get('unknown_metrics') != [] or decision.get('budgets',{}).get('allow_new_loads') is not True
            or busy):
        return 'RESOURCE_PRESSURE'
    if free < RESERVE_BYTES + required_bytes:
        return 'VRAM_HEADROOM'
    return 'ADMITTED_SHADOW'


class BatchProbe:
    """Explicit diagnostic only. No persistent device buffers or model eviction.

    GPU backend and context-managed lease are supplied by a trusted host. Lease
    yields (sample, controller_decision); it must coordinate inference admission
    and identify the same device as the backend. Missing lease means CPU only.
    """
    def __init__(self, *, accelerator=None, lease=None, clock=monotonic):
        self.accelerator, self.lease, self.clock = accelerator, lease, clock
        self._lock = Lock()
        self._last = None

    def compare(self, queries, rows, reference):
        if not self._lock.acquire(blocking=False):
            return {'status':'BUSY','production_result_changed':False}
        try:
            started=perf_counter()
            q,a=normalized_batch(queries,rows)
            ref=np.asarray(reference,dtype=np.float64)
            cpu=cpu_scores(q,a)
            cpu_ms=(perf_counter()-started)*1000
            if ref.shape!=cpu.shape or not np.isfinite(ref).all():
                raise ValueError('INVALID_REFERENCE')
            row={'schema':'waves.batch_probe.v1','status':'CPU_ONLY','rows':len(a),'channels':q.shape[0],
                 'dimensions':q.shape[1],'cpu_ms':cpu_ms,'cpu_max_delta':float(np.max(np.abs(cpu-ref))),
                 'cpu_top_changed':int(np.argmax(cpu.mean(axis=1)))!=int(np.argmax(ref.mean(axis=1))),
                 'gpu_status':'NO_BACKEND_OR_LEASE','production_result_changed':False,'action_authorized':False}
            if self.accelerator is None or self.lease is None:
                return row
            # Explicit GPU diagnostic is rate-limited independently of searches.
            now=self.clock()
            if self._last is not None and now-self._last<2.:
                row['gpu_status']='THROTTLED'
                return row
            self._last=now
            try:
                # float32 interleaved complex values, contiguous host buffers.
                q32=np.ascontiguousarray(q,dtype=np.complex64).view(np.float32)
                a32=np.ascontiguousarray(a,dtype=np.complex64).view(np.float32)
                needed=q32.nbytes+a32.nbytes+4*cpu.size
                row['device_payload_bytes']=needed
                gpu_started=perf_counter()
                with self.lease() as (sample,decision):
                    row['gpu_status']=gpu_admission(sample,decision,needed,now=self.clock())
                    if row['gpu_status']!='ADMITTED_SHADOW':
                        return row
                    actual=np.asarray(self.accelerator(q32,a32),dtype=np.float64)
                    if actual.shape!=cpu.shape or not np.isfinite(actual).all():
                        raise ValueError('INVALID_GPU_RESULT')
                row['gpu_ms']=(perf_counter()-gpu_started)*1000
                row['gpu_max_delta']=float(np.max(np.abs(actual-cpu)))
                row['gpu_top_changed']=int(np.argmax(actual.mean(axis=1)))!=int(np.argmax(cpu.mean(axis=1)))
                row['gpu_status']='MATCHED_SHADOW' if row['gpu_max_delta']<=1e-5 and not row['gpu_top_changed'] else 'DIVERGED'
            except Exception:
                row['gpu_status']='UNAVAILABLE'
            return row
        finally:
            self._lock.release()


OPENCL_SOURCE = r'''__kernel void cosine_rows(__global const float *q,
    __global const float *a, __global float *out, const int width,
    const int channels, __local float *scratch) {
    int group = get_group_id(0), lane = get_local_id(0), n = get_local_size(0);
    int c = group % channels;
    float acc = 0.0f;
    for (int j = lane; j < width; j += n) acc += q[c*width+j]*a[group*width+j];
    scratch[lane] = acc;
    barrier(CLK_LOCAL_MEM_FENCE);
    for (int step=n/2; step>0; step/=2) {
        if (lane<step) scratch[lane] += scratch[lane+step];
        barrier(CLK_LOCAL_MEM_FENCE);
    }
    if (lane==0) out[group]=scratch[0];
}'''


class OpenCLBatchBackend:
    """Optional PyOpenCL, existing host-owned GPU queue only; never creates context."""
    def __init__(self, queue):
        self.queue=queue

    def __call__(self,q,a):
        import pyopencl as cl
        queue=self.queue
        if not int(queue.device.type)&int(cl.device_type.GPU):
            raise ValueError('GPU_QUEUE_REQUIRED')
        if (q.dtype!=np.float32 or a.dtype!=np.float32 or q.ndim!=2 or a.ndim!=3
                or not 1<=len(a)<=MAX_ROWS or a.shape[1:]!=q.shape
                or not 1<=q.shape[0]<=2 or not 2<=q.shape[1]<=2*MAX_DIM
                or not q.flags.c_contiguous or not a.flags.c_contiguous):
            raise ValueError('INVALID_DEVICE_BATCH')
        out=np.empty(a.shape[:2],dtype=np.float32)
        allocated=[]
        try:
            program=cl.Program(queue.context,OPENCL_SOURCE).build()
            flags=cl.mem_flags
            for value in (q,a):
                allocated.append(cl.Buffer(queue.context,flags.READ_ONLY|flags.COPY_HOST_PTR,hostbuf=value))
            allocated.append(cl.Buffer(queue.context,flags.WRITE_ONLY,out.nbytes))
            local=64
            event=program.cosine_rows(queue,(out.size*local,),(local,),*allocated,
                                      np.int32(q.shape[1]),np.int32(q.shape[0]),cl.LocalMemory(local*4))
            cl.enqueue_copy(queue,out,allocated[-1],wait_for=[event],is_blocking=True)
            return out
        finally:
            try:
                queue.finish()
            finally:
                for buf in allocated:
                    buf.release()
