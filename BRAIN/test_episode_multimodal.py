import base64
from io import BytesIO
import sys
from types import SimpleNamespace
from PIL import Image
import pytest
from episode_multimodal import assemble_views


def node():
    return {'node_id':'ep','session_id':'scope','context':'moac-contours-1','payload':{
        'format':'moac-contours-1','source':'controlled_rgb','size':[8,8],
        'parts':[{'id':0,'rgb':[0,0,0],'contours':[[[1,1],[1,3],[3,3],[3,1]]]}], 'relations':[]}}


def row(modality='text',polarity='positive'):
    return {'scope':'scope','reference':'episode:ep','unit_id':'u'+polarity,'source_id':'s',
            'roles':{'episode':'ep','modality':modality,'subject':'x','predicate':'is_a','object':'y','polarity':polarity,'evidence_ref':'e'}}


def views(n=None,rows=None,**kwargs):
    return assemble_views(n or node(),rows or [row()],scope='scope',episode_id='ep',**kwargs)


def test_provenance_audio_and_conflict_without_claims():
    result=views(rows=[row(),row('audio','negative')])
    assert result['conceptual']['status']=='CONFLICTING_PROPOSALS'
    assert result['conceptual']['conflicts']==1
    assert result['audio']=={'status':'NOT_RECONSTRUCTED','proposal_references':1}
    assert result['visual']['status']=='NOT_REQUESTED'
    assert not result['facts_verified'] and not result['execution_authorized']


def test_scope_rejects_wrong_episode_and_evidence():
    n=node(); n['session_id']='other'
    with pytest.raises(ValueError): views(n)
    r=row(); r['reference']='episode:wrong'
    with pytest.raises(ValueError): views(rows=[r])


def test_visual_adapter_pins_copy_and_returns_png(monkeypatch):
    n=node()
    def recall(memory, ep, scope):
        assert memory.get_episodic_node('other') is None
        saved=memory.get_episodic_node(ep)
        assert saved['session_id']==scope
        saved['payload']['size'][0]=99
        assert memory.get_episodic_node(ep)['payload']['size']==[8,8]
        return Image.new('RGB',(8,8),'white'),{'consistent':True}
    monkeypatch.setitem(sys.modules,'moac_visual_codec',SimpleNamespace(recall_scene=recall))
    result=views(n,render_visual=True)['visual']
    assert result['status']=='RECONSTRUCTED_CONSISTENT'
    assert not result['original_pixels_verified']
    assert Image.open(BytesIO(base64.b64decode(result['png_base64']))).size==(8,8)
    assert n['payload']['size']==[8,8]


def test_inconsistent_or_bad_scene_never_returns_pixels(monkeypatch):
    calls=[]
    def recall(*args):
        calls.append(1)
        return Image.new('RGB',(8,8)),{'consistent':False}
    monkeypatch.setitem(sys.modules,'moac_visual_codec',SimpleNamespace(recall_scene=recall))
    r=views(render_visual=True)['visual']
    assert r=={'status':'INCONSISTENT_RECONSTRUCTION'}
    n=node();n['payload']['parts'][0]['contours'][0][0]=[900,900]
    assert views(n,render_visual=True)['visual']=={'status':'INVALID_STORED_SCENE'}
    assert len(calls)==1
    n=node();n['context']='ordinary'
    assert views(n,render_visual=True)['visual']=={'status':'UNAVAILABLE'}


def test_unknown_modality_and_codec_failure(monkeypatch):
    def fail(*args): raise RuntimeError('codec')
    monkeypatch.setitem(sys.modules,'moac_visual_codec',SimpleNamespace(recall_scene=fail))
    r=views(rows=[row('invented')],render_visual=True)
    assert r['evidence'][0]['modality']=='unknown'
    assert r['visual']=={'status':'UNAVAILABLE'}


def test_existing_recovery_opt_in_and_ambiguity(monkeypatch):
    from episode_reconstruction import recover_episode
    monkeypatch.setitem(sys.modules,'moac_conceptual_memory',SimpleNamespace(normalized=lambda s:s.strip().casefold()))
    a=row(); a.update(kind='relation',evidence='stored excerpt')
    b=row(); b.update(kind='relation',evidence='another excerpt',reference='episode:second'); b['roles']['episode']='second'
    class Memory:
        ambiguous=False
        reads=0
        def recall_episode_concepts(self,scope,value,*,role,limit):
            rows=[a,b] if self.ambiguous else [a]
            matches=[r for r in rows if r['roles'].get(role)==value]
            return {'scope':scope,'role':role,'value':value,'status':'CANDIDATES' if matches else 'NO_MATCH','truncated':False,'candidates':matches}
        def get_episodic_node(self,ep):
            self.reads+=1
            return node() if ep=='ep' else None
    m=Memory()
    legacy=recover_episode(m,'scope',[('subject','x')])
    assert 'multimodal' not in legacy and legacy['visual']['status']=='CODEC_REFERENCE_ONLY'
    new=recover_episode(m,'scope',[('subject','x')],include_views=True)
    assert new['semantic']==legacy['semantic'] and new['conceptual']==legacy['conceptual']
    assert new['multimodal']['evidence'][0]['modality']=='text'
    assert new['visual']['status']=='NOT_REQUESTED'
    assert m.reads==2
    m.ambiguous=True
    r=recover_episode(m,'scope',[('subject','x')],include_views=True,render_visual=True)
    assert r['status']=='AMBIGUOUS' and 'visual' not in r and m.reads==2


def test_controlled_scene_roundtrip():
    from PIL import ImageDraw, ImageChops
    from moac_visual_codec import observe_scene
    image=Image.new('RGB',(64,48),'white')
    draw=ImageDraw.Draw(image)
    draw.rectangle((2,3,22,31),'navy')
    draw.ellipse((35,12,54,34),'orange')
    n=node(); n['payload']=observe_scene(image)
    r=views(n,render_visual=True)['visual']
    assert r['status']=='RECONSTRUCTED_CONSISTENT'
    reconstructed=Image.open(BytesIO(base64.b64decode(r['png_base64'])))
    assert not ImageChops.difference(image,reconstructed).getbbox()
    assert not r['original_pixels_verified']
