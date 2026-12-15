from concurrent.futures import ThreadPoolExecutor
import sqlite3
import numpy as np
import pytest
from wave_packet_index import WavePacketIndex
from wave_packet_store import HEADER, WavePacketStore


def values(n=1):
    return np.full((2,16),n,dtype=np.complex64)


def test_reopen_exact_anchor_and_scope(tmp_path):
    a=WavePacketIndex(tmp_path)
    r=a.put('chat','ep:1','porta',values())
    b=WavePacketIndex(tmp_path)
    assert b.find('chat','porta')['references']==[{'reference':'ep:1','key':r['key']}]
    assert b.find('other','porta')['status']=='NO_MATCH'
    assert b.find('chat','port')['status']=='NO_MATCH'
    with pytest.raises(KeyError): b.get('other','ep:1')
    np.testing.assert_array_equal(b.get('chat','ep:1'),values())


def test_dedup_and_immutable_reference(tmp_path):
    a=WavePacketIndex(tmp_path,quota_bytes=HEADER.size+256)
    r=a.put('s','one','x',values())
    assert a.put('s','one','x',values())['deduplicated_reference']
    assert a.put('s','two','x',values())['key']==r['key']
    assert a.snapshot()['payload_files']==1
    with pytest.raises(ValueError,match='REFERENCE_CONFLICT'): a.put('s','one','x',values(2))
    with pytest.raises(ValueError,match='REFERENCE_CONFLICT'): a.put('s','one','y',values())
    assert a.find('s','x',limit=1)['status']=='TRUNCATED'


def test_quota_references_and_explicit_reclaim(tmp_path):
    a=WavePacketIndex(tmp_path,quota_bytes=HEADER.size+256)
    r=a.put('s','a','x',values()); a.put('s','b','x',values())
    with pytest.raises(ValueError,match='DISK_QUOTA'):a.put('s','c','x',values(2))
    assert a.release('s','a') and not a.release('s','a')
    with pytest.raises(ValueError,match='PACKET_REFERENCED'):a.reclaim(r['key'])
    assert a.release('s','b')
    assert a.snapshot()['payload_files']==1
    assert a.reclaim(r['key']) and not a.reclaim(r['key'])
    a.put('s','c','x',values(2))
    assert a.snapshot()['payload_files']==1


def test_orphans_count_and_policy_persists(tmp_path):
    s=WavePacketStore(tmp_path)
    r=s.put('s',values())
    a=WavePacketIndex(tmp_path,quota_bytes=r['file_bytes'])
    with pytest.raises(ValueError,match='DISK_QUOTA'):a.put('s','b','x',values(2))
    with pytest.raises(ValueError,match='QUOTA_POLICY_MISMATCH'):WavePacketIndex(tmp_path,quota_bytes=9999)
    assert a.reclaim(r['key'])


def test_concurrent_admission_respects_quota(tmp_path):
    quota=HEADER.size+256
    a=WavePacketIndex(tmp_path,quota_bytes=quota); b=WavePacketIndex(tmp_path,quota_bytes=quota)
    def attempt(args):
        store,n=args
        try:
            store.put('s',str(n),'x',values(n)); return 'ok'
        except ValueError as e: return str(e)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt,[(a,1),(b,2)]))==['DISK_QUOTA','ok']
    assert a.snapshot()['payload_bytes']==quota


def test_corruption_rejected_despite_cache(tmp_path):
    a=WavePacketIndex(tmp_path); r=a.put('s','a','x',values());a.get('s','a')
    path=tmp_path/(r['key']+'.bnwv');path.write_bytes(b'bad')
    with pytest.raises(ValueError,match='INTEGRITY_FAILURE'):a.get('s','a')
    assert a.snapshot()['references']==1


def test_unknown_schema_and_invalid_reference(tmp_path):
    a=WavePacketIndex(tmp_path)
    with pytest.raises(ValueError):a.put('s','','x',values())
    with sqlite3.connect(a.path) as con: con.execute('PRAGMA user_version=2')
    with pytest.raises(ValueError,match='UNSUPPORTED_INDEX_VERSION'):WavePacketIndex(tmp_path)



def test_existing_read_only_index_never_initializes_or_mutates(tmp_path):
    missing=tmp_path/'missing';missing.mkdir()
    with pytest.raises(sqlite3.Error):WavePacketIndex(missing,read_only=True)
    assert not list(missing.iterdir())
    a=WavePacketIndex(tmp_path,quota_bytes=4096)
    r=a.put('s','a','x',values(),allow_lossy=True,phase8=True)
    before={p:p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    b=WavePacketIndex(tmp_path,read_only=True,cache_bytes=0)
    assert b.quota_bytes==4096 and b.find('s','x')['status']=='CANDIDATES'
    codec,codes=b.get_for_scoring('s','a')
    assert codec=='phase8' and codes.shape==(2,16)
    for action in (lambda:b.put('s','b','x',values()),lambda:b.release('s','a'),lambda:b.reclaim(r['key'])):
        with pytest.raises(PermissionError):action()
    assert {p:p.read_bytes() for p in before}==before
