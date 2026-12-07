import hashlib
import sqlite3
import sys
from types import SimpleNamespace
import pytest
from shared_episode_recall import recall_shared_episode, skill_references


def row(uid='u',ref='episode:ep',scope='chat',polarity='positive'):
    return {'scope':scope,'reference':ref,'unit_id':uid,'source_id':'s'+uid,'kind':'relation','evidence':'stored excerpt',
            'roles':{'episode':'ep','subject':'porta','object':'eixo','predicate':'has_part','polarity':polarity,'modality':'visual','evidence_ref':'e'}}


class Memory:
    def __init__(self):
        self.episode_rows=[row()];self.related_rows=[row(),row('r','document:1'),row('other','episode:other')]
        self.calls=0;self.truncated=False
    def receipt(self,scope,value,role,rows,truncated=False):
        return {'scope':scope,'value':value,'role':role,'candidates':rows,'truncated':truncated,
                'status':'TRUNCATED' if truncated else 'CANDIDATES' if rows else 'NO_MATCH'}
    def recall_episode_concepts(self,scope,value,*,role,limit):
        return self.receipt(scope,value,role,[r for r in self.episode_rows if r['roles'].get(role)==value])
    def get_episodic_node(self,ep):
        return {'node_id':ep,'session_id':'chat','context':'ordinary','payload':{}}
    def recall_concept(self,scope,value,*,role,limit):
        self.calls+=1
        return self.receipt(scope,value,role,self.related_rows,self.truncated)


@pytest.fixture(autouse=True)
def normalization(monkeypatch):
    monkeypatch.setitem(sys.modules,'moac_conceptual_memory',SimpleNamespace(normalized=lambda s:' '.join(s.casefold().split())))


@pytest.fixture
def db(tmp_path):
    p=tmp_path/'pdag.db'
    with sqlite3.connect(p) as c:
        c.executescript('''CREATE TABLE concepts(id TEXT PRIMARY KEY);
          CREATE TABLE concept_skill_routes(concept_id TEXT,route_key TEXT,PRIMARY KEY(concept_id,route_key));
          CREATE TABLE pdag_nodes(context_key TEXT PRIMARY KEY,version INT,teacher_verified INT,is_myelinated INT,is_active INT,pipeline_spec TEXT);
          INSERT INTO concepts VALUES ('porta'),('other');
          INSERT INTO pdag_nodes VALUES ('ok',2,1,1,1,'secret steps'),('disabled',1,1,1,0,'x'),('unverified',1,0,1,1,'x'),('weak',1,1,0,1,'x'),('other',1,1,1,1,'x');
          INSERT INTO concept_skill_routes VALUES ('porta','ok'),('porta','disabled'),('porta','unverified'),('porta','weak'),('other','other');''')
    return p


def test_shared_read_and_dedup(db):
    m=Memory(); before=hashlib.sha256(db.read_bytes()).digest()
    r=recall_shared_episode(m,'chat',[('subject','porta')],pdag=SimpleNamespace(db_path=db),skill_concept='porta')
    assert r['episode']['semantic'][0]['text']=='stored excerpt'
    assert [x['unit_id'] for x in r['related']['references']]==['r']
    assert [x['route_key'] for x in r['procedural']['references']]==['ok']
    assert r['procedural']['mapping_status']=='HOST_NOMINATION_UNVERIFIED'
    assert not r['execution_authorized'] and 'secret steps' not in repr(r)
    assert hashlib.sha256(db.read_bytes()).digest()==before


def test_no_automatic_skill_and_no_label_mapping(db):
    m=Memory(); p=SimpleNamespace(db_path=db)
    assert recall_shared_episode(m,'chat',[('subject','porta')],pdag=p)['procedural']['status']=='NOT_REQUESTED'
    assert recall_shared_episode(m,'chat',[('subject','porta')],pdag=p,skill_concept='other')['procedural']['status']=='EXPLICIT_CANONICAL_ANCHOR_REQUIRED'


def test_truncation_and_bad_scope_fail_closed(db):
    m=Memory(); m.truncated=True
    r=recall_shared_episode(m,'chat',[('subject','porta')],pdag=SimpleNamespace(db_path=db),skill_concept='porta')
    assert r['related']['status']=='TRUNCATED' and r['procedural']['status']=='INCOMPLETE_EVIDENCE'
    m.truncated=False;m.related_rows.append(row('bad','document:bad',scope='other'))
    r=recall_shared_episode(m,'chat',[('subject','porta')])
    assert r['related']=={'status':'UNAVAILABLE','references':[]}


def test_ambiguous_and_conflicting_episode_never_lookup(db):
    m=Memory(); b=row('b','episode:other'); b['roles']['episode']='other';m.episode_rows.append(b)
    assert recall_shared_episode(m,'chat',[('subject','porta')])['status']=='AMBIGUOUS'
    assert m.calls==0
    m.episode_rows=[row(),row('b',polarity='negative')]
    r=recall_shared_episode(m,'chat',[('subject','porta')],pdag=SimpleNamespace(db_path=db),skill_concept='porta')
    assert r['procedural']['status']=='CONFLICTING_PROPOSALS' and m.calls==0


def test_missing_and_truncated_skill_store(db,tmp_path):
    missing=tmp_path/'missing.db'
    assert skill_references(missing,'porta')['status']=='UNAVAILABLE' and not missing.exists()
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO pdag_nodes VALUES ('ok2',1,1,1,1,'x')")
        c.execute("INSERT INTO concept_skill_routes VALUES ('porta','ok2')")
    assert skill_references(db,'porta',limit=1)=={'status':'TRUNCATED','references':[]}
