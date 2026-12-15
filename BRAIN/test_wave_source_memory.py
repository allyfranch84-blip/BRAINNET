import hashlib
import sqlite3
import zlib
import numpy as np
import pytest
from moac_conceptual_memory import _json,_sha
from wave_source_memory import SourceWaveMemory,read_unit
from wave_packet_index import WavePacketIndex


class Engine:
    dim=256
    def generate_vector(self,label):
        seed=int.from_bytes(hashlib.sha256(label.encode()).digest()[:8],'little')
        return np.exp(1j*np.random.default_rng(seed).uniform(-np.pi,np.pi,self.dim).astype(np.float32)).astype(np.complex64)
    def bind(self,a,b): return a*b
    def bundle(self,parts): return np.exp(1j*np.angle(np.sum(parts,axis=0))).astype(np.complex64)
    def text_to_hypervector(self,text): return self.bundle([self.generate_vector(s) for s in text.split()])


@pytest.fixture
def source(tmp_path):
    path=tmp_path/'hmem.db'; folder=tmp_path/'derived'; folder.mkdir()
    text='A porta possui dobradiça.'; digest=_sha(text); raw=text.encode()
    roles={'subject':'porta','predicate':'has_part','object':'dobradiça','episode':'ep','modality':'visual'}
    unit=dict(kind='relation',roles=roles,gloss='',start=0,end=len(text))
    sid=_sha(_json(['document','episode:ep',digest])); uid=_sha(_json([sid,unit]))
    with sqlite3.connect(path) as c:
        c.executescript('''CREATE TABLE hmem_concept_sources(scope TEXT,source_id TEXT,kind TEXT,reference TEXT,label TEXT,digest TEXT,compressed BLOB,chars INT,raw_bytes INT,created REAL,PRIMARY KEY(scope,source_id));
          CREATE TABLE hmem_concept_units(scope TEXT,unit_id TEXT,source_id TEXT,kind TEXT,roles TEXT,gloss TEXT,start INT,end INT,ordinal INT,PRIMARY KEY(scope,unit_id));
          CREATE TABLE hmem_nodes(node_id TEXT PRIMARY KEY,session_id TEXT);''')
        c.execute('INSERT INTO hmem_nodes VALUES (?,?)',('ep','chat'))
        c.execute('INSERT INTO hmem_concept_sources VALUES (?,?,?,?,?,?,?,?,?,?)',('chat',sid,'document','episode:ep','proposal',digest,zlib.compress(raw),len(text),len(raw),1.))
        c.execute('INSERT INTO hmem_concept_units VALUES (?,?,?,?,?,?,?,?,?)',('chat',uid,sid,'relation',_json(roles),'',0,len(text),0))
    return path,folder,uid,sid


def adapter(source,allowed=lambda s:s=='chat'):
    path,folder,_,_=source
    return SourceWaveMemory(path,Engine(),WavePacketIndex(folder),scope_allowed=allowed)


def test_admit_reopen_and_compare_source(source):
    path,_,uid,sid=source; digest=hashlib.sha256(path.read_bytes()).digest()
    a=adapter(source); r=a.admit('chat',uid)
    assert r['source_id']==sid and r['codec']=='raw' and not r['facts_verified']
    assert a.admit('chat',uid)['deduplicated_reference']
    b=adapter(source); np.testing.assert_array_equal(a.get('chat',uid),b.get('chat',uid))
    result=b.compare_source('chat',uid)
    assert result['max_relative_error']==0 and result['min_cosine']==pytest.approx(1)
    assert hashlib.sha256(path.read_bytes()).digest()==digest
    assert b.catalog.find('chat','porta')['status']=='CANDIDATES'


def test_denied_and_cross_scope(source):
    path,_,uid,_=source
    a=adapter(source,lambda s:False)
    with pytest.raises(PermissionError): a.admit('chat',uid)
    assert a.catalog.snapshot()['references']==0
    with pytest.raises(KeyError): read_unit(path,'other',uid)


def test_removed_source_refuses_cached_derivative(source):
    path,_,uid,_=source; a=adapter(source); a.admit('chat',uid);a.get('chat',uid)
    with sqlite3.connect(path) as c: c.execute('DELETE FROM hmem_concept_units')
    with pytest.raises(KeyError):a.get('chat',uid)
    assert a.catalog.snapshot()['references']==1


def test_source_corruption_and_identity_mismatch(source):
    path,_,uid,_=source; a=adapter(source)
    with sqlite3.connect(path) as c: c.execute("UPDATE hmem_concept_units SET gloss='changed'")
    with pytest.raises(ValueError,match='SOURCE_IDENTITY_MISMATCH'):a.admit('chat',uid)
    with sqlite3.connect(path) as c:c.execute("UPDATE hmem_concept_sources SET compressed=x'01'")
    with pytest.raises(ValueError,match='SOURCE_CORRUPT'):a.admit('chat',uid)
    assert a.catalog.snapshot()['references']==0


def test_episode_moved_and_revoked_scope(source):
    path,_,uid,_=source; enabled=[True];a=adapter(source,lambda s:enabled[0]);a.admit('chat',uid)
    enabled[0]=False
    with pytest.raises(PermissionError):a.get('chat',uid)
    enabled[0]=True
    with sqlite3.connect(path) as c: c.execute("UPDATE hmem_nodes SET session_id='other'")
    with pytest.raises(ValueError,match='EPISODE_UNAVAILABLE'):a.get('chat',uid)


def test_source_phase8_roundtrip_regenerate_and_no_mutation(source):
    path,_,uid,_=source
    digest=hashlib.sha256(path.read_bytes()).digest()
    a=adapter(source)
    original=a._vectors(a._read('chat',uid))
    with pytest.raises(ValueError,match='INVALID_POLICY'):a.admit('chat',uid,phase8=True)
    r=a.admit('chat',uid,allow_lossy=True,phase8=True)
    assert r['codec']=='phase8'
    b=adapter(source)
    assert b.admit('chat',uid,allow_lossy=True,phase8=True)['deduplicated_reference']
    assert b.compare_source('chat',uid)['min_cosine']>=.9999
    np.testing.assert_array_equal(b.regenerate_from_source('chat',uid),original)
    # No silent overwrite of immutable references, or migration of source data.
    with pytest.raises(ValueError,match='REFERENCE_CONFLICT'):b.admit('chat',uid)
    assert hashlib.sha256(path.read_bytes()).digest()==digest
    with sqlite3.connect(path) as con:con.execute('DELETE FROM hmem_concept_units')
    with pytest.raises(KeyError):b.regenerate_from_source('chat',uid)



def test_public_wave_recall_reads_existing_catalog_without_mutation(tmp_path):
    from memory_recall import public_wave_recall
    from moac_conceptual_memory import PUBLIC_SCOPE
    path=tmp_path/'hmem_memory.db';folder=tmp_path/'derived';folder.mkdir()
    text='A porta possui dobradiça.';raw=text.encode();digest=_sha(text)
    roles={'subject':'porta','predicate':'has_part','object':'dobradiça'}
    unit=dict(kind='relation',roles=roles,gloss='',start=0,end=len(text))
    reference='https://example.org/porta'
    sid=_sha(_json(['public',reference,digest]));uid=_sha(_json([sid,unit]))
    with sqlite3.connect(path) as con:
        con.executescript('''CREATE TABLE hmem_concept_sources(scope TEXT,source_id TEXT,kind TEXT,reference TEXT,label TEXT,digest TEXT,compressed BLOB,chars INT,raw_bytes INT,created REAL,PRIMARY KEY(scope,source_id));
          CREATE TABLE hmem_concept_units(scope TEXT,unit_id TEXT,source_id TEXT,kind TEXT,roles TEXT,gloss TEXT,start INT,end INT,ordinal INT,PRIMARY KEY(scope,unit_id));''')
        con.execute('INSERT INTO hmem_concept_sources VALUES (?,?,?,?,?,?,?,?,?,?)',(PUBLIC_SCOPE,sid,'public',reference,'porta',digest,zlib.compress(raw),len(text),len(raw),1.))
        con.execute('INSERT INTO hmem_concept_units VALUES (?,?,?,?,?,?,?,?,?)',(PUBLIC_SCOPE,uid,sid,'relation',_json(roles),'',0,len(text),0))
    engine=Engine()
    catalog=WavePacketIndex(folder)
    memory=SourceWaveMemory(path,engine,catalog,scope_allowed=lambda s:s==PUBLIC_SCOPE)
    assert memory.admit(PUBLIC_SCOPE,uid,allow_lossy=True,phase8=True)['codec']=='phase8'
    before={p:p.read_bytes() for p in [path,*folder.iterdir()] if p.is_file()}
    r=public_wave_recall(path,folder,engine,'porta',scope_available=lambda:True)
    assert r['status']=='CANDIDATES' and r['matches'][0]['unit_id']==uid
    assert r['quantized_search']['phase8_scored']==1
    assert not r['matches'][0]['facts_verified'] and not r['execution_authorized']
    assert {p:p.read_bytes() for p in before}==before
    assert public_wave_recall(path,folder,engine,'porta',scope_available=lambda:False)['status']=='SCOPE_UNAVAILABLE'
    assert public_wave_recall(path,folder,engine,'porta',scope_available=lambda:True,
        resources={'state':'CRITICAL'})['status']=='RESOURCE_DEFERRED'
    missing=tmp_path/'missing'
    assert public_wave_recall(path,missing,engine,'porta',scope_available=lambda:True)['status']=='UNAVAILABLE'
    assert not missing.exists()
