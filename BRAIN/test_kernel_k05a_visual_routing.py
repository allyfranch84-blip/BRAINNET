import numpy as np
from PIL import Image
import pytest
from model_role import role,generation_blocked,catalog_roles
from conversation_policy import choose_model
from visual_feature_scan import scan_frame
from visual_representation import validate_visual,parse_visual
from operational_self import report

def test_embedding_role_not_generation():
    assert role('all-minilm:latest')=='EMBEDDING_ONLY'
    assert role('nomic-embed-text:latest')=='EMBEDDING_ONLY'
    assert role('alias:latest',{'details':{'family':'bert'}})=='EMBEDDING_ONLY'
    assert role('alias:latest',{'capabilities':['embedding']})=='EMBEDDING_ONLY'
    assert role('alias:latest',{'capabilities':['completion','vision']})=='VISION_TEXT'
    assert generation_blocked('all-minilm:latest')
    assert choose_model(['all-minilm:latest'],'FAST','all-minilm:latest') is None
    assert choose_model(['all-minilm:latest','qwen2.5:0.5b'],'FAST','all-minilm:latest')=='qwen2.5:0.5b'

def test_catalog_unknown_is_not_verified():
    assert catalog_roles([{'name':'alias'},{'name':'qwen2.5:7b'}])=={'alias':'UNKNOWN','qwen2.5:7b':'TEXT_GENERATION'}

def test_identity_invalid_encoder_config():
    from test_kernel_k04e_self_model import bridge
    r=report(bridge(),{'model':'all-minilm:latest','automatic':False})
    assert 'indevidamente' in r['reply'] and r['operational_self']['model_role']=='EMBEDDING_ONLY'

def test_flat_frame_has_no_edges_or_non_dc_energy():
    s=scan_frame(Image.new('RGB',(1920,1080),(32,64,128)),1)
    assert s['summary']['edge_regions']==0 and s['summary']['radial_power']==[0,0,0]
    assert s['summary']['model_calls']==0
    assert s['visual']['color']=='204080'*(48*27)
    assert s['visual']['cols']==48 and s['visual']['rows']==27
    assert validate_visual(s['visual'])==s['visual']

def test_frequency_distinguishes_smooth_and_stripes():
    x=np.arange(384)
    def signal(k):
        v=np.rint(128+100*np.sin(2*np.pi*k*x/384)).astype(np.uint8)
        a=np.tile(v,(216,1))
        return scan_frame(Image.fromarray(a).convert('RGB'),2)['summary']
    low=signal(2);high=signal(21)
    assert low['radial_power'][0]>.8 and high['radial_power'][2]>.8
    assert high['edge_density']>low['edge_density']
    assert not high['semantic_verified'] and not high['action_authorized']

def test_nontext_geometry_and_filters():
    a=np.zeros((216,384,3),np.uint8)
    a[50:170,100:300]=[192,48,96]
    r=scan_frame(Image.fromarray(a),1)
    assert r['summary']['regions'] and r['summary']['edge_density']>0
    assert len(r['visual']['spectrum'])==1152
    assert r['visual']['contrast']!=r['visual']['edges']
    assert r['summary']['regions'][0]['kind']=='edge_region'

def test_validation_rejects_invalid_geometry_and_channels():
    v=scan_frame(Image.new('RGB',(30,20)),1)['visual']
    for invalid in ({**v,'cols':49},{**v,'color':'a'},{**v,'spectrum':'x'*1152}):
        with pytest.raises(ValueError):validate_visual(invalid)
    import json
    with pytest.raises(ValueError):parse_visual('/visual json '+json.dumps(v))

def test_ocr_semantic_prompt_receives_pixel_features():
    from browser_context_read import interpretation_prompt
    info=scan_frame(Image.new('RGB',(60,40)),1)['summary']
    p=interpretation_prompt('O que está na tela?',{'source':'OCR_MONITOR','blocks':[{'id':'1','text':'texto','rect':[0,0,10,10]}],'visual_features':info})
    assert 'pixel_features' in p and 'frequências' in p and 'não identidade' in p
