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
