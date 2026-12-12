import hashlib
import subprocess
import sys
from pathlib import Path
import numpy as np
import pytest
from wave_packet_store import WavePacketStore, HEADER


def test_default_exact_reopen_and_scope(tmp_path):
    a=np.arange(128,dtype=np.float32).reshape(2,64).astype(np.complex64)+1j
    s=WavePacketStore(tmp_path)
    r=s.put('task',a)
    assert r['codec']=='raw' and r['file_bytes']==HEADER.size+a.nbytes
    s2=WavePacketStore(tmp_path)
    assert s2.get('task',r['key']).tobytes()==a.tobytes()
    with pytest.raises(ValueError,match='SCOPE_MISMATCH'): s2.get('other',r['key'])
    assert s2.put('task',a)['key']==r['key']
    assert s2.put('other',a)['key']!=r['key']


def test_lossy_opt_in_and_fallback(tmp_path):
    s=WavePacketStore(tmp_path)
    a=np.tile(np.exp(1j*np.arange(128)).astype(np.complex64),(8,1))
    raw=s.put('t',a)
    compact=s.put('t',a,allow_lossy=True)
    assert compact['codec']=='harmonic' and compact['file_bytes']<raw['file_bytes']
    np.testing.assert_allclose(s.get('t',compact['key']),a,atol=1e-6)
    assert s.put('t',np.eye(8),allow_lossy=True)['codec']=='raw'


def test_cache_bound_mutation_eviction(tmp_path):
    s=WavePacketStore(tmp_path,cache_bytes=256,cache_entries=2)
    keys=[s.put('t',np.full((2,16),n,dtype=np.complex64))['key'] for n in (1,2)]
    a=s.get('t',keys[0]);a[:]=99
    assert np.all(s.get('t',keys[0])==1)
    s.get('t',keys[1])
    state=s.snapshot()
    assert state['cache_bytes']==256 and state['cache_entries']==1 and state['counts']['evictions']==1
    s.clear_cache(); assert s.snapshot()['cache_bytes']==0
    s0=WavePacketStore(tmp_path,cache_bytes=0);s0.get('t',keys[0]);assert s0.snapshot()['cache_entries']==0


def test_corruption_and_forced_verify(tmp_path):
    s=WavePacketStore(tmp_path); a=np.ones((2,8),dtype=np.complex64)
    key=s.put('t',a)['key'];s.get('t',key)
    path=tmp_path/(key+'.bnwv'); data=path.read_bytes();path.write_bytes(data[:-1]+bytes([data[-1]^1]))
    assert np.all(s.get('t',key)==1) # cached snapshot, not fresh disk verification
    with pytest.raises(ValueError,match='INTEGRITY_FAILURE'):s.get('t',key,verify=True)
    with pytest.raises(ValueError,match='INTEGRITY_FAILURE'):s.get('t',key)
    with pytest.raises(ValueError,match='EXISTING_PACKET_CORRUPT'):s.put('t',a)


def test_version_and_path_validation(tmp_path):
    s=WavePacketStore(tmp_path);key=s.put('t',np.ones((2,8)))['key']
    data=bytearray((tmp_path/(key+'.bnwv')).read_bytes());data[4]=2
    unknown=hashlib.sha256(data).hexdigest();(tmp_path/(unknown+'.bnwv')).write_bytes(data)
    with pytest.raises(ValueError,match='INVALID_HEADER'):s.get('t',unknown)
    with pytest.raises(ValueError):s.get('t','../other')
    with pytest.raises(FileNotFoundError):s.get('t','0'*64)
    with pytest.raises(FileNotFoundError):WavePacketStore(tmp_path/'missing')
    assert not (tmp_path/'missing').exists()


def test_recovery_in_fresh_process(tmp_path):
    s=WavePacketStore(tmp_path);a=np.ones((4,32),dtype=np.complex64)*1j
    key=s.put('t',a,allow_lossy=True)['key']
    script='import sys,numpy as np; from wave_packet_store import WavePacketStore; a=WavePacketStore(sys.argv[1]).get("t",sys.argv[2]); assert a.shape==(4,32) and np.allclose(a,1j)'
    subprocess.run([sys.executable,'-c',script,str(tmp_path),key],cwd=Path(__file__).parent,check=True,timeout=15)


def test_failed_write_cleans_temporary(tmp_path,monkeypatch):
    s=WavePacketStore(tmp_path)
    def fail(*args): raise OSError('simulated')
    monkeypatch.setattr('wave_packet_store.os.replace',fail)
    with pytest.raises(OSError):s.put('t',np.ones((2,8)))
    assert list(tmp_path.iterdir())==[]


def test_phase8_cold_roundtrip_legacy_compatibility_and_corruption(tmp_path):
    rng=np.random.default_rng(5)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,(2,10000))).astype(np.complex64)
    s=WavePacketStore(tmp_path,cache_bytes=0)
    legacy=s.put('s',a)
    with pytest.raises(ValueError,match='INVALID_POLICY'):s.put('s',a,phase8=True)
    compact=s.put('s',a,allow_lossy=True,phase8=True)
    assert compact['codec']=='phase8'
    assert compact['file_bytes']==HEADER.size+20000
    assert legacy['file_bytes']==HEADER.size+160000
    b=WavePacketStore(tmp_path,cache_bytes=0)
    np.testing.assert_array_equal(b.get('s',legacy['key']),a)
    restored=b.get('s',compact['key'],verify=True)
    assert np.max(np.abs(restored-a))<.015
    with pytest.raises(ValueError,match='SCOPE_MISMATCH'):b.get('other',compact['key'])
    p=tmp_path/(compact['key']+'.bnwv')
    raw=p.read_bytes()
    assert raw[4:6]==bytes([2,2])
    p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
    with pytest.raises(ValueError,match='INTEGRITY_FAILURE'):b.get('s',compact['key'],verify=True)
