import io
from unittest.mock import Mock
import pytest
from PIL import Image
from browser_visual_capture import prepare_capture,capture_summary,validate_dimensions,same_capture_context
from embedded_browser import EmbeddedBrowser

URL='https://example.org/'
KEY='web-'+'a'*32

def image_bytes():
    s=io.BytesIO();Image.new('RGB',(320,240),'red').save(s,format='PNG');return s.getvalue()

def test_png_metadata_preview_and_ttl():
    raw=image_bytes()
    snap=prepare_capture(raw,url=URL,generation=2,requested_size=(320,240),started=9,now=10)
    assert snap['pixels']==76800 and snap['elapsed_ms']==1000 and snap['png']==raw
    assert snap['preview'] and len(snap['sha256'])==64
    summary=capture_summary(snap,now=11)
    assert not {'png','preview','url','sha256'}&summary.keys()
    assert capture_summary(snap,now=70)=={'status':'EXPIRED'}

def test_invalid_png_and_dimensions():
    with pytest.raises(ValueError):prepare_capture(b'not png',url=URL,generation=0,requested_size=(320,240),started=0)
    with pytest.raises(ValueError):validate_dimensions(4096,4096)

def row():
    control=Mock();control.Visible=True;control.CoreWebView2.Source=URL
    control.ClientSize.Width=320;control.ClientSize.Height=240
    return {'ready':True,'status':'LOADED','generation':2,'control':control}

def test_context_revalidated():
    r=row()
    kw=dict(row=r,url=URL,generation=2,size=(320,240),active=KEY,key=KEY)
    assert same_capture_context(**kw)
    r['generation']=3
    assert not same_capture_context(**kw)
    r['generation']=2;r['control'].ClientSize.Width=321
    assert not same_capture_context(**kw)

def test_explicit_authorization_required_before_native_access():
    b=EmbeddedBrowser(None)
    with pytest.raises(PermissionError):b._capture_viewport(KEY,{},{})

def test_discard_prevents_late_capture_and_releases_snapshot():
    b=EmbeddedBrowser(None);r=row()
    r['visual_capture']={'status':'PENDING'}
    b._capture_job={'row':r,'discard':False}
    b._discard_capture(r)
    assert r['visual_capture'] is None and b._capture_job['discard']

def test_snapshot_requires_active_current_document():
    b=EmbeddedBrowser(None);r=row();b.active=KEY
    import time
    now=time.monotonic()
    snap=prepare_capture(image_bytes(),url=URL,generation=2,requested_size=(320,240),started=now,now=now)
    r['visual_capture']=snap
    assert b._visual_snapshot(KEY,r,snap['capture_id']) is snap
    r['control'].CoreWebView2.Source='https://example.org/changed'
    assert b._visual_snapshot(KEY,r,snap['capture_id']) is None
