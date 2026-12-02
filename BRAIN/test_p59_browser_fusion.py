import io,json
import pytest
from PIL import Image
from browser_perceptual_fusion import parse_layout,plan_regions,fuse_snapshot,pixel_rect
URL='https://example.org/'
def layout(**kwargs):
    d={'url':URL,'viewport':[640,360],'scroll':[0,0],'dpr':1,'visual':[0,0,1],'text':[],'visual_regions':[],'truncated':False}
    d.update(kwargs)
    return parse_layout(json.dumps(d),URL)
def snap():
    b=io.BytesIO();Image.new('RGB',(640,360),'white').save(b,format='PNG')
    return {'width':640,'height':360,'png':b.getvalue(),'capture_id':'test'}
def test_dom_only_skips_ocr():
    l=layout(text=[{'rect':[0,0,200,30],'text':'DOM'}])
    r=fuse_snapshot(snap(),l,lambda _:pytest.fail('redundant OCR'))
    assert r['ocr_calls']==0 and r['dom_count']==1
def test_visual_roi_and_dedup():
    l=layout(text=[{'rect':[0,0,100,30],'text':'already'}],visual_regions=[{'rect':[0,0,300,100],'kind':'CANVAS'}])
    def ocr(_):return [{'texto':'already','x':0,'y':0,'w':90,'h':20,'confianca':.9},{'texto':'new','x':110,'y':0,'w':80,'h':20,'confianca':.95}]
    r=fuse_snapshot(snap(),l,ocr)
    assert r['duplicates']==1 and r['ocr_rows'][0]['text']=='new' and r['ocr_calls']==1
def test_bounds_and_budget():
    l=layout(visual_regions=[{'rect':[0,0,640,360],'kind':'IMG'}])
    _,regions=plan_regions(l,(1280,720))
    assert len(regions)<=8 and sum((r['rect'][2]-r['rect'][0])*(r['rect'][3]-r['rect'][1]) for r in regions)<=921600
    with pytest.raises(ValueError):pixel_rect([0,0,100,100],l,(1280,360))
def test_cancel_and_ocr_failure():
    l=layout()
    assert fuse_snapshot(snap(),l,lambda _:[],cancelled=lambda:True)['status']=='CANCELLED'
    def fail(_):raise RuntimeError()
    assert fuse_snapshot(snap(),l,fail)['status']=='PARTIAL'
def test_changed_url_and_zoom():
    with pytest.raises(ValueError):layout(url='https://example.org/other')
    with pytest.raises(ValueError):layout(visual=[0,0,2])


def test_inline_dom_fragments_deduplicate_full_phrase():
    from browser_perceptual_fusion import duplicate_dom_text
    dom=[{'rect':(0,0,45,20),'text':'Neuro'},{'rect':(46,0,110,20),'text':'plasticidade'}]
    assert duplicate_dom_text((0,0,110,20),'Neuro plasticidade',dom)
    assert not duplicate_dom_text((0,0,110,20),'Neuro plasticidade adicional',dom)
    assert not duplicate_dom_text((0,100,110,120),'Neuro plasticidade',dom)

def test_auto_perception_scope_and_cadence():
    from embedded_browser import EmbeddedBrowser
    from unittest.mock import Mock
    host=EmbeddedBrowser(None);key='web-'+'a'*32;host.active=key
    control=Mock();control.Visible=True;control.CoreWebView2.Source=URL
    row={'ready':True,'status':'LOADED','control':control,'auto_perception_url':URL}
    host._start_fusion=Mock()
    assert host._auto_perception_tick(key,row,now=100)
    assert not host._auto_perception_tick(key,row,now=110)
    assert host._auto_perception_tick(key,row,now=130)
    control.CoreWebView2.Source='https://example.org/other'
    assert not host._auto_perception_tick(key,row,now=200)
    control.CoreWebView2.Source=URL;host.active=None
    assert not host._auto_perception_tick(key,row,now=200)
    assert host._start_fusion.call_count==2


def test_controls_snapshot_hit_and_ambiguity():
    from browser_perceptual_fusion import hit_test_sample
    l=layout(controls=[{'rect':[10,10,110,40],'role':'textbox','name':'Pergunte','enabled':True,'center_hit':True},
                       {'rect':[80,10,130,40],'role':'button','name':'Enviar','enabled':True,'center_hit':False}])
    r=fuse_snapshot(snap(),l,lambda _:[])
    assert len(r['controls'])==2
    assert hit_test_sample(r,20,20)['status']=='CANDIDATE'
    assert hit_test_sample(r,90,20)['status']=='AMBIGUOUS'
    assert not hit_test_sample(r,90,20)['action_authorized']
    assert hit_test_sample(r,300,300)['status']=='EMPTY_SAMPLE'
    with pytest.raises(ValueError):hit_test_sample(r,640,10)

def test_nested_scroll_changes_fingerprint():
    from browser_perceptual_fusion import layout_fingerprint
    a=layout(scroll_regions=[{'rect':[0,0,200,200],'scroll':[0,0]}])
    b=layout(scroll_regions=[{'rect':[0,0,200,200],'scroll':[0,70]}])
    assert layout_fingerprint(a)!=layout_fingerprint(b)
    assert a!=b

def test_exact_reuse_no_new_ocr():
    from browser_perceptual_fusion import reusable_fusion,layout_fingerprint
    l=layout()
    previous={'snapshot_sha':'abc','layout_fingerprint':layout_fingerprint(l),
              'result':{'status':'OBSERVED_SAMPLE','ocr_calls':4,'ocr_pixels':1000,'capture_id':'old'}}
    s={'sha256':'abc','capture_id':'new'}
    r=reusable_fusion(previous,s,l)
    assert r['capture_id']=='new' and r['ocr_calls']==0 and r['reused_exact']
    assert reusable_fusion(previous,dict(s,sha256='different'),l) is None
    assert reusable_fusion(previous,s,layout(scroll=[0,10])) is None

def test_reject_invalid_control_and_nested_scroll():
    with pytest.raises(ValueError):layout(controls=[{'rect':[0,0,10,10],'role':'password','name':'secret','enabled':True,'center_hit':True}])
    with pytest.raises(ValueError):layout(scroll_regions=[{'rect':[0,0,20,20],'scroll':[0,'bad']}])
