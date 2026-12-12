"""Experimental bounded compression of complex64 channels; no storage writes."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic, perf_counter
import numpy as np
from wave_multipolar import _channels


@dataclass(frozen=True)
class WavePacket:
    shape: tuple
    modes: tuple
    payload: bytes
    codec: str

    @property
    def payload_bytes(self):
        return len(self.payload) + 2*len(self.modes)


def restore(packet):
    k,d=packet.shape
    if type(k) is not int or type(d) is not int or not 2<=k<=16 or not 1<=d<=16384:
        raise ValueError('invalid dimensions')
    modes=packet.modes
    if packet.codec=='raw' and not modes and len(packet.payload)==k*d*8:
        out=np.frombuffer(packet.payload,dtype='<c8').reshape(k,d).copy()
    elif packet.codec=='phase8' and not modes and len(packet.payload)==k*d:
        from qfhrr_core import DensePhaseQuantizer
        phases=np.frombuffer(packet.payload,dtype=np.uint8).reshape(k,d)
        quantizer=DensePhaseQuantizer(d,8)
        out=np.stack([quantizer.reconstruct(row) for row in phases])
    elif (packet.codec=='harmonic' and 1<=len(modes)<k and len(set(modes))==len(modes)
          and all(type(i) is int and 0<=i<k for i in modes) and len(packet.payload)==len(modes)*d*8):
        coeff=np.zeros((k,d),dtype=np.complex64)
        coeff[list(modes)]=np.frombuffer(packet.payload,dtype='<c8').reshape(len(modes),d)
        out=np.fft.ifft(coeff,axis=0,norm='ortho').astype(np.complex64)
    else:
        raise ValueError('invalid packet')
    if not np.isfinite(out).all():
        raise ValueError('nonfinite reconstruction')
    return out


def fidelity(a,b):
    a,b=a.astype(np.complex128),b.astype(np.complex128)
    na,nb=np.linalg.norm(a,axis=1),np.linalg.norm(b,axis=1)
    diff=np.linalg.norm(a-b,axis=1)
    error=np.divide(diff,na,out=np.where(diff==0,0.,np.inf),where=na>0)
    cos=np.divide(np.sum((a.conj()*b).real,axis=1),na*nb,out=np.where((na==0)&(nb==0),1.,0.),where=na*nb>0)
    return float(error.max()),float(np.clip(cos,-1,1).min())


def compress(values, *, max_error=.05, min_cosine=.999):
    """Try energy-ranked modes; require both bounds for every original channel."""
    if not 0<=max_error<=.1 or not .99<=min_cosine<=1:
        raise ValueError('invalid fidelity policy')
    a=_channels(values)
    k,d=a.shape
    raw=WavePacket((k,d),(),a.astype('<c8').tobytes(),'raw')
    coeff=np.fft.fft(a.astype(np.complex128),axis=0,norm='ortho')
    energy=np.sum(np.abs(coeff)**2,axis=1)
    order=np.argsort(-energy,kind='stable')
    for m in range(1,k):
        if m*d*8+2*m>=raw.payload_bytes:
            break
        modes=tuple(int(i) for i in order[:m])
        with np.errstate(over='ignore',invalid='ignore'):
            selected=coeff[list(modes)].astype('<c8')
        if not np.isfinite(selected).all():
            continue
        packet=WavePacket((k,d),modes,selected.tobytes(),'harmonic')
        try:
            err,cos=fidelity(a,restore(packet))
        except ValueError:
            continue
        if err<=max_error and cos>=min_cosine:
            return packet,{'max_relative_error':err,'min_cosine':cos}
    return raw,{'max_relative_error':0.,'min_cosine':1.}


def compress_phase8(values):
    """Cold unit-phasor codec. Reject magnitude-bearing data, check fidelity.

    8-bit phase preserves the unit-circle algebra better than aggressive
    coordinate quantization. Original evidence remains the authority.
    Prefer the established harmonic/raw fallback when not eligible.
    """
    a=_channels(values)
    if np.allclose(np.abs(a),1.,atol=1e-4,rtol=0):
        codes=(np.rint(np.angle(a.astype(np.complex128))*(256/(2*np.pi))).astype(np.int32)%256).astype(np.uint8)
        packet=WavePacket(a.shape,(),codes.tobytes(),'phase8')
        err,cos=fidelity(a,restore(packet))
        if err<=.015 and cos>=.9999:
            return packet,{'max_relative_error':err,'min_cosine':cos}
    return compress(a)


class ShadowCompression:
    """Compare candidate ranking after compression; never retain vectors or IDs."""
    def __init__(self, *, clock=monotonic):
        self.clock=clock
        self._lock=Lock()
        self._last=None
        self._latest=None
        self._counts=dict(evaluated=0,compressed=0,changed=0,skipped=0,invalid=0)

    def compare(self, query, candidates, similarity):
        with self._lock:
            now=self.clock()
            if not 2<=len(candidates)<=16 or (self._last is not None and now-self._last<1.):
                self._counts['skipped']+=1
                return
            self._last=now
        start=perf_counter()
        try:
            a=_channels(candidates)
            packet,metrics=compress(a)
            rebuilt=restore(packet)
            before=np.array([float(similarity(query,v)) for v in a])
            after=np.array([float(similarity(query,v)) for v in rebuilt])
            if not np.isfinite(before).all() or not np.isfinite(after).all():
                raise ValueError('invalid similarity')
            changed=int(np.argmax(before))!=int(np.argmax(after))
            row={**metrics,'codec':packet.codec,'channels':len(a),'dimensions':a.shape[1],
                 'original_bytes':a.nbytes,'encoded_bytes':packet.payload_bytes,
                 'top_changed':changed,'max_score_delta':float(np.max(np.abs(before-after))),
                 'elapsed_ms':(perf_counter()-start)*1000}
        except Exception:
            with self._lock:
                self._counts['invalid']+=1
            return
        # Experimental comparison only; never replaces the existing rank.
        import os
        if os.getenv('BRAINNET_TURBOQUANT_SHADOW')=='1':
            try:
                row['turboquant_fhrr']=turboquant_fhrr_probe(query,a)
            except Exception:
                row['turboquant_fhrr']={'status':'UNAVAILABLE','production_result_changed':False}
        with self._lock:
            self._counts['evaluated']+=1
            self._counts['compressed']+=int(packet.codec=='harmonic')
            self._counts['changed']+=int(changed)
            self._latest=row

    def snapshot(self):
        with self._lock:
            return {'schema':'waves.adaptive_codec.v1','status':'EXPERIMENTAL',
                    'counts':dict(self._counts),'latest':dict(self._latest) if self._latest else None,
                    'production_result_changed':False,'action_authorized':False}


def turboquant_fhrr_probe(query, candidates, *, seed=42):
    """Blockwise TurboQuant-inspired 2-bit centroid + 1-bit QJL score probe.

    Realify complex unit phasors; use shared 64-coordinate orthogonal rotation
    and independent Gaussian residual sketch. This is a bounded adaptation,
    not the paper's full-dimensional distribution or a persistent codec.
    Compare phase-only 3-bit quantization on the same exact ranking.
    """
    a=_channels(candidates)
    q=np.asarray(query,dtype=np.complex64)
    d=a.shape[1]
    if (q.shape!=(d,) or not np.isfinite(q).all()
            or not np.allclose(np.abs(a),1,atol=1e-4,rtol=0)
            or not np.allclose(np.abs(q),1,atol=1e-4,rtol=0)):
        raise ValueError('unit FHRR phasors required')
    start=perf_counter()
    width=64
    pad=(-2*d)%width
    def blocks(z):
        z=np.stack((z.real,z.imag),axis=-1).reshape(-1,2*d)
        return np.pad(z,((0,0),(0,pad))).reshape(len(z),-1,width).astype(np.float64)
    rng=np.random.default_rng(seed)
    rotation,_=np.linalg.qr(rng.standard_normal((width,width)))
    gaussian=rng.standard_normal((width,width))
    x=blocks(a)
    y=blocks(q[None,:])[0]
    xr=x@rotation
    yr=y@rotation
    rms=np.sqrt(np.mean(xr*xr,axis=-1))
    scaled=np.divide(xr,rms[...,None],out=np.zeros_like(xr),where=rms[...,None]>0)
    # Gaussian Lloyd-Max 2-bit centroids, approximate for finite blocks.
    levels=np.array([-1.5104,-.4528,.4528,1.5104])
    idx=np.digitize(scaled,[-.9816,0.,.9816]).astype(np.uint8)
    # Actual packed representation: 4 two-bit codes per byte.
    groups=idx.reshape(*idx.shape[:-1],-1,4)
    packed=np.sum(groups<<np.array([0,2,4,6],dtype=np.uint8),axis=-1,dtype=np.uint8)
    decoded=((packed[...,None]>>np.array([0,2,4,6],dtype=np.uint8))&3).reshape(idx.shape)
    scale=rms.astype('<f4')
    base=levels[decoded]*scale[...,None]
    residual=xr-base
    norm=np.linalg.norm(residual,axis=-1).astype('<f4')
    signs=np.packbits(residual@gaussian.T>=0,axis=-1,bitorder='little')
    decoded_sign=np.unpackbits(signs,axis=-1,bitorder='little').astype(np.float64)*2-1
    # Estimate the real inner product, normalized like FHRR similarity.
    raw_scores=np.sum(base*yr,axis=(1,2))/d
    correction=(np.sqrt(np.pi/2)/width)*np.sum(
        norm*np.sum(decoded_sign*(yr@gaussian.T),axis=-1),axis=-1)/d
    scores=raw_scores+correction
    exact=np.real(a@q.conj())/d
    phases=np.rint(np.angle(a)*(8/(2*np.pi))).astype(np.int16)%8
    phase_bits=np.packbits(((phases[...,None]>>np.arange(3))&1).astype(np.uint8)
                          .reshape(len(a),-1),axis=-1,bitorder='little')
    phase_decoded=np.unpackbits(phase_bits,axis=-1,bitorder='little')[:,:3*d].reshape(len(a),d,3)
    phase_codes=phase_decoded@np.array([1,2,4])
    phase_scores=np.real(np.exp(2j*np.pi*phase_codes/8)@q.conj())/d
    def metrics(approx):
        delta=approx-exact
        k=min(3,len(a))
        true_top=np.argsort(-exact,kind='stable')[:k]
        approx_top=np.argsort(-approx,kind='stable')[:k]
        return {'top_changed':bool(true_top[0]!=approx_top[0]),
                'top3_overlap':len(set(true_top)&set(approx_top))/k,
                'mean_absolute_score_error':float(np.mean(np.abs(delta))),
                'max_score_delta':float(np.max(np.abs(delta)))}
    return {'schema':'waves.turboquant_fhrr_probe.v1','status':'SHADOW_ONLY',
            'dimensions':d,'channels':len(a),'original_bytes':a.nbytes,
            'turboquant_payload_bytes':packed.nbytes+signs.nbytes+scale.nbytes+norm.nbytes,
            'phase3_payload_bytes':phase_bits.nbytes,
            'shared_transform_bytes':rotation.nbytes+gaussian.nbytes,
            'block_width':width,'seed':seed,'base_only':metrics(raw_scores),
            'turboquant':metrics(scores),'phase3':metrics(phase_scores),
            'elapsed_ms':(perf_counter()-start)*1000,
            'production_result_changed':False,'action_authorized':False,
            'persistent_storage_changed':False,'kv_replaced':False}


class TurboQuantFHRR:
    """Reusable score-only 2-bit + QJL packet for unit FHRR phasors.

    Packets contain 32 bytes per 64 real coordinates, with two float32
    scales. Shared transforms are immutable and counted separately.
    This is not an exact decoder or an algebra replacement.
    """
    def __init__(self, dimension, *, seed=42):
        if type(dimension) is not int or not 2<=dimension<=16384:
            raise ValueError('INVALID_DIMENSION')
        self.dim=dimension
        self.blocks=(2*dimension+63)//64
        rng=np.random.default_rng(seed)
        self.rotation=np.linalg.qr(rng.standard_normal((64,64)))[0]
        self.gaussian=rng.standard_normal((64,64))
        self.rotation.setflags(write=False)
        self.gaussian.setflags(write=False)
        self.levels=np.array([-1.5104,-.4528,.4528,1.5104])
        self.levels.setflags(write=False)

    @property
    def transform_bytes(self):
        return self.rotation.nbytes+self.gaussian.nbytes+self.levels.nbytes

    @property
    def packet_bytes(self):
        return self.blocks*32

    def _rotate(self,v):
        v=np.asarray(v,dtype=np.complex64)
        if v.shape!=(self.dim,) or not np.isfinite(v).all() or not np.allclose(np.abs(v),1,atol=1e-4,rtol=0):
            raise ValueError('UNIT_PHASOR_REQUIRED')
        x=np.stack((v.real,v.imag),axis=-1).reshape(-1).astype(np.float64)
        x=np.pad(x,(0,self.blocks*64-len(x))).reshape(-1,64)
        return np.einsum('bi,ij->bj',x,self.rotation,optimize=False)

    def pack(self,v):
        x=self._rotate(v)
        rms=np.sqrt(np.mean(x*x,axis=-1)).astype('<f4')
        scaled=np.divide(x,rms[:,None],out=np.zeros_like(x),where=rms[:,None]>0)
        idx=np.digitize(scaled,[-.9816,0.,.9816]).astype(np.uint8)
        packed=np.sum(idx.reshape(-1,16,4)<<np.array([0,2,4,6],dtype=np.uint8),axis=-1,dtype=np.uint8)
        residual=x-self.levels[idx]*rms[:,None]
        norm=np.linalg.norm(residual,axis=-1).astype('<f4')
        signs=np.packbits(np.einsum('bi,ji->bj',residual,self.gaussian,optimize=False)>=0,axis=-1,bitorder='little')
        return packed.tobytes()+signs.tobytes()+rms.tobytes()+norm.tobytes()

    def prepare_query(self,v):
        y=self._rotate(v)
        return y,np.einsum('bi,ji->bj',y,self.gaussian,optimize=False)

    def score(self,packet,prepared):
        if not isinstance(packet,bytes) or len(packet)!=self.packet_bytes:
            raise ValueError('INVALID_TQ_PACKET')
        y,gy=prepared
        if y.shape!=(self.blocks,64) or gy.shape!=y.shape or not np.isfinite(y).all() or not np.isfinite(gy).all():
            raise ValueError('INVALID_TQ_QUERY')
        n=self.blocks
        p=np.frombuffer(packet,dtype=np.uint8,count=16*n).reshape(n,16)
        idx=((p[...,None]>>np.array([0,2,4,6],dtype=np.uint8))&3).reshape(n,64)
        signs=np.unpackbits(np.frombuffer(packet,dtype=np.uint8,count=8*n,offset=16*n).reshape(n,8),axis=-1,bitorder='little').astype(np.float64)*2-1
        rms=np.frombuffer(packet,dtype='<f4',count=n,offset=24*n)
        norm=np.frombuffer(packet,dtype='<f4',count=n,offset=28*n)
        if not np.isfinite(rms).all() or not np.isfinite(norm).all() or np.any(rms<0) or np.any(norm<0):
            raise ValueError('INVALID_TQ_SCALE')
        base=np.sum(self.levels[idx]*rms[:,None]*y)
        residual=(np.sqrt(np.pi/2)/64)*np.sum(norm*np.sum(signs*gy,axis=-1))
        value=float((base+residual)/self.dim)
        if not np.isfinite(value):
            raise ValueError('INVALID_TQ_SCORE')
        return value
