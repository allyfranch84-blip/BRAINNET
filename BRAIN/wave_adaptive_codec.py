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
