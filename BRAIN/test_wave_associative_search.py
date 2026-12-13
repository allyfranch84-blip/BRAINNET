import sqlite3
import zlib
import numpy as np
import pytest
from moac_conceptual_memory import _json,_sha
from test_wave_source_memory import source,adapter


def add_unit(path,subject,obj,text,scope='chat'):
    digest=_sha(text); raw=text.encode(); ref='doc:'+subject
    roles={'subject':subject,'predicate':'has_part','object':obj}
    unit=dict(kind='relation',roles=roles,gloss='',start=0,end=len(text))
    sid=_sha(_json(['document',ref,digest])); uid=_sha(_json([sid,unit]))
    with sqlite3.connect(path) as c:
        c.execute('INSERT INTO hmem_concept_sources VALUES (?,?,?,?,?,?,?,?,?,?)',(scope,sid,'document',ref,'proposal',digest,zlib.compress(raw),len(text),len(raw),1.))
        c.execute('INSERT INTO hmem_concept_units VALUES (?,?,?,?,?,?,?,?,?)',(scope,uid,sid,'relation',_json(roles),'',0,len(text),0))
    return uid


def populate(source):
    path,_,uid,_=source; a=adapter(source); a.admit('chat',uid)
    others=[add_unit(path,'carro','roda','carro roda motor'),add_unit(path,'livro','página','livro página papel')]
    for u in others:a.admit('chat',u)
    return a,uid,others


def test_partial_roles_and_text_recover_target(source):
    a,uid,_=populate(source)
    r=a.search('chat',roles={'object':'dobradiça'},text='porta possui',limit=2)
    assert r['status']=='CANDIDATES' and r['ranked'][0]['unit_id']==uid
    assert r['baseline'][0]==uid and r['eligible']==3
    assert r['ranked'][0]['exact_role_fraction']==1
    assert not r['facts_verified'] and 'excerpt' not in r['ranked'][0]
    assert a.search('chat',roles={'object':'dobradiça'})['ranked'][0]['unit_id']==uid


def test_text_only_and_reopen(source):
    a,_,others=populate(source);b=adapter(source)
    r=b.search('chat',text='livro página papel')
    assert r['ranked'][0]['unit_id']==others[1]
    assert r['ranked'][0]['text_cosine']==pytest.approx(1)
    assert r['ranked'][0]['role_cosine'] is None


def test_bounded_scan_and_scope(source):
    a,_,_=populate(source)
    r=a.search('chat',text='porta',limit=1,max_candidates=1)
    assert r['status']=='INCOMPLETE' and r['truncated'] and r['examined']==1
    with pytest.raises(PermissionError): a.search('other',text='porta')
    with pytest.raises(ValueError): a.search('chat',roles={'scope':'other'})
    with pytest.raises(ValueError): a.search('chat')


def test_missing_source_and_corrupt_packet_excluded(source):
    path,folder,_,_=source;a,uid,others=populate(source)
    with sqlite3.connect(path) as c:c.execute('DELETE FROM hmem_concept_units WHERE unit_id=?',(uid,))
    key=a.catalog.find('chat','carro')['references'][0]['key']
    (folder/(key+'.bnwv')).write_bytes(b'bad')
    r=a.search('chat',text='porta')
    assert r['status']=='INCOMPLETE' and r['invalid']==2 and r['eligible']==1
    assert r['ranked'][0]['unit_id']==others[1]


def test_deadline_and_revoked_permission(source,monkeypatch):
    a,_,_=populate(source)
    ticks=iter([0.,3.,3.,3.]);monkeypatch.setattr('wave_associative_search.monotonic',lambda:next(ticks))
    r=a.search('chat',text='porta',seconds=1.)
    assert r['deadline_reached'] and r['examined']==0 and r['status']=='INCOMPLETE'
    monkeypatch.undo()
    calls=[0]
    def permitted(scope):
        calls[0]+=1;return calls[0]<3
    a.scope_allowed=permitted
    with pytest.raises(PermissionError): a.search('chat',text='porta')


def test_cold_phase8_packets_are_consumed_by_existing_search(source):
    path,_,uid,_=source
    a=adapter(source)
    others=[add_unit(path,'carro','roda','carro roda motor'),add_unit(path,'livro','página','livro página papel')]
    for u in [uid]+others:
        assert a.admit('chat',u,allow_lossy=True,phase8=True)['codec']=='phase8'
    b=adapter(source)
    r=b.search('chat',roles={'object':'dobradiça'},text='porta possui',limit=2)
    assert r['status']=='CANDIDATES' and r['ranked'][0]['unit_id']==uid
    assert r['baseline'][0]==uid and r['eligible']==3
    assert not r['facts_verified'] and not r['action_authorized']



def test_quantized_search_consumes_codes_without_complex_candidate_reconstruction(source,monkeypatch):
    from wave_adaptive_codec import restore
    import wave_packet_store
    path,_,uid,_=source
    a=adapter(source)
    others=[add_unit(path,'carro','roda','carro roda motor'),add_unit(path,'livro','página','livro página papel')]
    for u in [uid]+others:
        assert a.admit('chat',u,allow_lossy=True,phase8=True)['codec']=='phase8'
    b=adapter(source)
    baseline=b.search('chat',roles={'object':'dobradiça'},text='porta possui',limit=3,quantized=False)
    b.catalog.store.clear_cache()
    def forbidden(*args,**kwargs):
        raise AssertionError('complex candidate reconstruction on phase8 search')
    monkeypatch.setattr(wave_packet_store,'restore',forbidden)
    actual=b.search('chat',roles={'object':'dobradiça'},text='porta possui',limit=3)
    assert actual['status']=='CANDIDATES'
    assert [r['unit_id'] for r in actual['ranked']]==[r['unit_id'] for r in baseline['ranked']]
    np.testing.assert_allclose([r['similarity'] for r in actual['ranked']],
                               [r['similarity'] for r in baseline['ranked']],atol=1e-10)
    r=actual['quantized_search']
    assert r['phase8_scored']==3 and r['decoded_scored']==0
    assert r['candidate_code_bytes']*8==r['equivalent_complex_payload_bytes']
    assert b.catalog.store.snapshot()['cache_entries']==0
    assert not actual['facts_verified'] and not actual['action_authorized']


def test_quantized_search_mixed_legacy_and_corruption(source):
    path,folder,uid,_=source
    a=adapter(source)
    legacy=add_unit(path,'livro','página','livro página papel')
    a.admit('chat',legacy)
    p=a.admit('chat',uid,allow_lossy=True,phase8=True)
    r=a.search('chat',text='porta possui',quantized=True)
    assert r['quantized_search']['phase8_scored']==1
    assert r['quantized_search']['decoded_scored']==1
    with pytest.raises(PermissionError):a.search('other',text='porta',quantized=True)
    (folder/(p['key']+'.bnwv')).write_bytes(b'bad')
    r=a.search('chat',text='porta possui',quantized=True)
    assert r['invalid']==1 and r['status']=='INCOMPLETE'
    assert r['quantized_search']['phase8_scored']==0
    assert r['ranked'][0]['unit_id']==legacy
