from copy import deepcopy
from types import SimpleNamespace
from PIL import Image, ImageDraw
from moac_visual_codec import observe_scene
from visual_scene import validate_scene
from wave_memory_outline import memory_outline
from episode_chat_recall import reconstruct_chat, ScopedEpisodeReader
from test_wave_multimodal_recall import stored, recall


def test_contours_use_existing_scene_without_pixels():
    image=Image.new('RGB',(64,48),'white')
    ImageDraw.Draw(image).rectangle((2,3,22,31),'navy')
    scene=observe_scene(image)
    spec=memory_outline(scene)
    assert validate_scene(spec)==spec
    assert len(spec['shapes'])==4 and all(a[0]=='line' and a[-1]=='gray' for a in spec['shapes'])
    assert 'captura original' in spec['title']
    assert 'png_base64' not in repr(spec)
    scale=min(960/64,660/48)
    assert max(a[1] for a in spec['shapes'])-min(a[1] for a in spec['shapes'])==20*scale


def test_limits_and_invalid_geometry_abstain():
    image=Image.new('RGB',(100,100),'white')
    ImageDraw.Draw(image).rectangle((2,3,22,31),'navy')
    scene=observe_scene(image)
    big=deepcopy(scene);big['parts'][0]['contours']=[[[i,3] for i in range(70)]]
    assert memory_outline(big) is None
    bad=deepcopy(scene);bad['parts'][0]['contours']=[[[100,3],[1,1]]]
    assert memory_outline(bad) is None
    point=deepcopy(scene);point['parts'][0]['contours']=[[[1,1]]]
    assert memory_outline(point) is None


def test_explicit_chat_opt_in_prepares_visual_without_png(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    kwargs=dict(default_path=stored,scope_available=lambda s:s=='chat')
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    monkeypatch.delenv('BRAINNET_WAVES_MEMORY_OUTLINE',raising=False)
    assert 'visual' not in reconstruct_chat(host,'janela',**kwargs)
    monkeypatch.setenv('BRAINNET_WAVES_MEMORY_OUTLINE','1')
    r=reconstruct_chat(host,'janela',**kwargs)
    assert r['visual']==validate_scene(r['visual'])
    assert r['reconstruction']['visual']['outline_prepared']
    assert not r['reconstruction']['visual']['image_delivered']
    assert 'png_base64' not in repr(r) and 'pode ser arquivada' in r['reply']
    assert not r['dispatched']
    monkeypatch.delenv('BRAINNET_WAVES_MULTIMODAL_RECALL')
    assert 'visual' not in reconstruct_chat(host,'janela',**kwargs)


def test_scope_switch_drops_outline(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    original=ScopedEpisodeReader.read_reconstruction_record
    def switched(self,eid):
        node=original(self,eid);host._active_workspace_chat='other';return node
    monkeypatch.setattr(ScopedEpisodeReader,'read_reconstruction_record',switched)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    monkeypatch.setenv('BRAINNET_WAVES_MEMORY_OUTLINE','1')
    r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
    assert r['status']=='UNAVAILABLE' and 'visual' not in r
