"""Explicit experimental disk packets; no automatic production memory migration."""
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path
from threading import RLock
import os
import struct
import tempfile
import numpy as np
from wave_adaptive_codec import WavePacket, compress, compress_phase8, restore
from wave_multipolar import _channels

# Magic, version, codec, channels, modes, dimensions, scope digest, mode order,
# admission-time worst relative error and minimum cosine. Payload is little endian.
HEADER = struct.Struct('>4sBBBBI32s16sdd')
MAX_FILE = HEADER.size + 16*16384*8


def _scope(value):
    if not isinstance(value,str) or not 1<=len(value)<=128 or any(ord(c)<32 for c in value):
        raise ValueError('INVALID_SCOPE')
    return sha256(value.encode('utf-8')).digest()


def _key(value):
    if not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('INVALID_KEY')
    return value


def _encode(values, scope, allow_lossy, *, phase8=False):
    a=_channels(values)
    if type(allow_lossy) is not bool or type(phase8) is not bool or (phase8 and not allow_lossy):
        raise ValueError('INVALID_POLICY')
    if allow_lossy:
        packet,metrics=compress_phase8(a) if phase8 else compress(a)
    else:
        packet=WavePacket(a.shape,(),a.astype('<c8').tobytes(),'raw')
        metrics={'max_relative_error':0.,'min_cosine':1.}
    k,d=packet.shape
    codec_id={'raw':0,'harmonic':1,'phase8':2}[packet.codec]
    header=HEADER.pack(b'BNWV',2 if codec_id==2 else 1,codec_id,k,len(packet.modes),d,scope,
                       bytes(packet.modes).ljust(16,b'\0'),metrics['max_relative_error'],metrics['min_cosine'])
    return header+packet.payload, packet.codec, metrics


def _validated_packet(data, scope, key):
    if not HEADER.size<=len(data)<=MAX_FILE or sha256(data).hexdigest()!=key:
        raise ValueError('INTEGRITY_FAILURE')
    magic,version,codec,k,m,d,stored_scope,order,err,cos=HEADER.unpack_from(data)
    if magic!=b'BNWV' or (version,codec) not in ((1,0),(1,1),(2,2)) or not 2<=k<=16 or not 1<=d<=16384 or m>=k or any(order[m:]):
        raise ValueError('INVALID_HEADER')
    if stored_scope!=scope:
        raise ValueError('SCOPE_MISMATCH')
    if codec==0 and (m!=0 or err!=0. or cos!=1.) or codec==1 and (not 1<=m<k or not 0<=err<=.05 or not .999<=cos<=1.):
        raise ValueError('INVALID_FIDELITY_METADATA')
    if codec==2 and (m!=0 or not 0<=err<=.015 or not .9999<=cos<=1.):
        raise ValueError('INVALID_FIDELITY_METADATA')
    return WavePacket((k,d),tuple(order[:m]),data[HEADER.size:],{0:'raw',1:'harmonic',2:'phase8'}[codec])


def _decode(data, scope, key):
    return restore(_validated_packet(data,scope,key))


class WavePacketStore:
    """Trusted host-owned directory, immutable content IDs, bounded decoded RAM cache.

    The cache is a snapshot: verify=True forces disk validation. Integrity is not
    encryption or authentication. No disk quota, automatic capture, or eviction.
    """
    def __init__(self, directory, *, cache_bytes=8*1024*1024, cache_entries=64):
        if type(cache_bytes) is not int or not 0<=cache_bytes<=64*1024*1024 or type(cache_entries) is not int or not 1<=cache_entries<=256:
            raise ValueError('INVALID_CACHE_BUDGET')
        self.root=Path(directory).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError('INVALID_DIRECTORY')
        self.cache_bytes=cache_bytes
        self.cache_entries=cache_entries
        self._cache=OrderedDict()
        self._bytes=0
        self._lock=RLock()
        self._counts=dict(hits=0,misses=0,evictions=0)

    def _path(self,key):
        return self.root/(_key(key)+'.bnwv')

    def _read(self,key):
        with self._path(key).open('rb') as f:
            return f.read(MAX_FILE+1)

    def put(self,scope,values,*,allow_lossy=False,phase8=False):
        """Explicit admission only. Original source stays authoritative."""
        ident=_scope(scope)
        data,codec,metrics=_encode(values,ident,allow_lossy,phase8=phase8)
        return self._publish(data,codec,metrics)

    def _publish(self,data,codec,metrics):
        key=sha256(data).hexdigest()
        path=self._path(key)
        with self._lock:
            if path.exists():
                if self._read(key)!=data:
                    raise ValueError('EXISTING_PACKET_CORRUPT')
            else:
                temporary=None
                try:
                    with tempfile.NamedTemporaryFile(dir=self.root,prefix='.bnwv-',delete=False) as f:
                        temporary=Path(f.name)
                        f.write(data)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(temporary,path)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
        return {'key':key,'codec':codec,'file_bytes':len(data),**metrics,'action_authorized':False}

    def _drop(self,cache_key):
        old=self._cache.pop(cache_key,None)
        if old is not None:
            self._bytes-=len(old[1])

    def get(self,scope,key,*,verify=False):
        ident=_scope(scope)
        cache_key=(ident,_key(key))
        with self._lock:
            if not verify and cache_key in self._cache:
                self._counts['hits']+=1
                shape,data=self._cache[cache_key]
                self._cache.move_to_end(cache_key)
                return np.frombuffer(data,dtype='<c8').reshape(shape).copy()
            self._counts['misses']+=1
            self._drop(cache_key)
            out=_decode(self._read(key),ident,key)
            if out.nbytes<=self.cache_bytes:
                while self._cache and (self._bytes+out.nbytes>self.cache_bytes or len(self._cache)>=self.cache_entries):
                    _,old=self._cache.popitem(last=False)
                    self._bytes-=len(old[1])
                    self._counts['evictions']+=1
                self._cache[cache_key]=(out.shape,out.astype('<c8').tobytes())
                self._bytes+=out.nbytes
            return out

    def get_for_scoring(self,scope,key):
        """Fresh verified packet, without populating the decoded cache.

        Phase8 returns read-only uint8 codes; legacy formats retain the
        original complex decoding path. Never expose unvalidated payloads.
        """
        ident=_scope(scope)
        key=_key(key)
        with self._lock:
            packet=_validated_packet(self._read(key),ident,key)
            if packet.codec=='phase8':
                k,d=packet.shape
                if len(packet.payload)!=k*d:
                    raise ValueError('INVALID_PHASE_PAYLOAD')
                return 'phase8',np.frombuffer(packet.payload,dtype=np.uint8).reshape(k,d)
            return packet.codec,restore(packet)

    def clear_cache(self):
        with self._lock:
            self._cache.clear()
            self._bytes=0

    def snapshot(self):
        with self._lock:
            return {'schema':'waves.packet_store.v1','cache_bytes':self._bytes,'cache_limit_bytes':self.cache_bytes,
                    'cache_entries':len(self._cache),'counts':dict(self._counts),'action_authorized':False}
