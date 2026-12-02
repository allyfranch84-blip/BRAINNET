"""Bounded native viewport snapshots. No disk, OCR, inference or desktop capture."""
import base64
import hashlib
import io
import time
from uuid import uuid4

MAX_PIXELS = 8_400_000
MAX_BYTES = 16 * 1024 * 1024
PREVIEW_SIZE = (960, 540)
TTL_SECONDS = 60
TIMEOUT_SECONDS = 10

def validate_dimensions(width, height):
    if (type(width) is not int or type(height) is not int or
            not 24 <= width <= 4096 or not 24 <= height <= 4096 or width*height > MAX_PIXELS):
        raise ValueError('Viewport fora do orçamento visual.')
    return width, height

def prepare_capture(raw, *, url, generation, requested_size, started, now=None, capture_id=None):
    """Validate actual PNG bytes and retain exact original, with bounded UI preview."""
    from PIL import Image
    if not isinstance(raw,bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('Captura vazia ou acima do limite de bytes.')
    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Captura não é PNG.')
    now = time.monotonic() if now is None else now
    with Image.open(io.BytesIO(raw)) as image:
        if image.format != 'PNG':
            raise ValueError('Formato visual inválido.')
        width,height=validate_dimensions(*image.size)
        image.load()
        preview=image.convert('RGB')
        preview.thumbnail(PREVIEW_SIZE,Image.Resampling.LANCZOS)
        target=io.BytesIO()
        preview.save(target,format='JPEG',quality=75)
        encoded=base64.b64encode(target.getvalue()).decode('ascii')
    return {'status':'OBSERVED','capture_id':capture_id or uuid4().hex,
            'source':'WEBVIEW2_CAPTURE_PREVIEW','scope':'rendered_viewport_only',
            'url':url,'generation':generation,'width':width,'height':height,
            'requested_width':requested_size[0],'requested_height':requested_size[1],
            'pixels':width*height,'png_bytes':len(raw),
            'sha256':hashlib.sha256(raw).hexdigest(),
            'captured_at':now,'elapsed_ms':round(max(0,now-started)*1000),
            'png':raw,'preview':encoded}

def capture_summary(snapshot, *, now=None):
    if snapshot is None:return None
    now=time.monotonic() if now is None else now
    if snapshot.get('status')=='OBSERVED' and now-snapshot['captured_at']>=TTL_SECONDS:
        return {'status':'EXPIRED'}
    # Never send bytes or base64 in status polling.
    return {k:v for k,v in snapshot.items() if k not in ('png','preview','captured_at','url','generation','sha256')}

def same_capture_context(*, row, url, generation, size, active, key):
    if not row.get('ready') or row.get('status')!='LOADED' or row.get('generation')!=generation or active!=key:
        return False
    control=row['control']
    return bool(control.Visible and str(control.CoreWebView2.Source)==url and
                (int(control.ClientSize.Width),int(control.ClientSize.Height))==size)
