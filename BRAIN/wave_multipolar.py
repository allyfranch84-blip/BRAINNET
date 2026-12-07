"""Experimental harmonic multiplexing; complex FHRR channels, not quantum states."""
import numpy as np


def _channels(values):
    a = np.asarray(values, dtype=np.complex64)
    if a.ndim != 2 or not 2 <= a.shape[0] <= 16 or not 1 <= a.shape[1] <= 16384 or not np.isfinite(a).all():
        raise ValueError('invalid channels')
    return a


def encode(values, modes=None):
    a = _channels(values)
    k = len(a)
    modes = k if modes is None else modes
    if type(modes) is not int or not 1 <= modes <= k:
        raise ValueError('invalid mode count')
    return np.fft.fft(a, axis=0, norm='ortho')[:modes].astype(np.complex64)


def decode(coefficients, channels):
    c = np.asarray(coefficients, dtype=np.complex64)
    if type(channels) is not int or not 2 <= channels <= 16 or c.ndim != 2 or not 1 <= len(c) <= channels or not 1 <= c.shape[1] <= 16384 or not np.isfinite(c).all():
        raise ValueError('invalid coefficients')
    return np.fft.ifft(c, n=channels, axis=0, norm='ortho').astype(np.complex64)


def keyed_bundle(values, modes, *, seed=42):
    a = _channels(values)
    if type(modes) is not int or not 1 <= modes <= len(a):
        raise ValueError('invalid mode count')
    keys = np.exp(1j*np.random.default_rng(seed).uniform(-np.pi,np.pi,a.shape)).astype(np.complex64)
    out = np.zeros((modes,a.shape[1]),dtype=np.complex64)
    for i, row in enumerate(a):
        out[i % modes] += row*keys[i]
    # Phase-only FHRR bundling, with reproducible independent binding keys.
    return np.exp(1j*np.angle(out)).astype(np.complex64)


def keyed_recover(bundle, channels, *, seed=42):
    b = np.asarray(bundle,dtype=np.complex64)
    if type(channels) is not int or not 2 <= channels <= 16 or b.ndim != 2 or not 1 <= len(b) <= channels or not 1 <= b.shape[1] <= 16384 or not np.isfinite(b).all():
        raise ValueError('invalid bundle')
    keys = np.exp(1j*np.random.default_rng(seed).uniform(-np.pi,np.pi,(channels,b.shape[1]))).astype(np.complex64)
    return b[np.arange(channels)%len(b)]*np.conj(keys)


def signed_cosines(reference, recovered):
    a = _channels(reference)
    b = _channels(recovered)
    if a.shape != b.shape:
        raise ValueError('shape mismatch')
    den = np.linalg.norm(a,axis=1)*np.linalg.norm(b,axis=1)
    return np.clip(np.divide(np.sum((np.conj(a)*b).real,axis=1),den,out=np.zeros(len(a),dtype=np.float32),where=den>1e-12),-1,1)


def probe(values, modes=None):
    a = _channels(values)
    c = encode(a,modes)
    b = decode(c,len(a))
    return {'schema':'waves.multipolar.v1','status':'EXPERIMENTAL','channels':len(a),
            'dimensions':a.shape[1],'modes':len(c),'input_bytes':a.nbytes,'encoded_bytes':c.nbytes,
            'relative_error':float(np.linalg.norm(a-b)/max(float(np.linalg.norm(a)),1e-12)),
            'mean_cosine':float(np.mean(signed_cosines(a,b))), 'action_authorized':False}
