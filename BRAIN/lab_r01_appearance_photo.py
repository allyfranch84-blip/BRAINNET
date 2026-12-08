"""K05d.7: offline photograph transformation diagnostic, not a video benchmark.
Supply the CC0 scikit-image coffee.png bytes explicitly. No downloads or capture.
"""
import hashlib
import io
import json
import platform
import statistics
import sys
import time
from pathlib import Path
from PIL import Image, ImageEnhance, __version__ as pillow_version
from visual_temporal import associate_object_samples
from visual_object_appearance import compare_appearance

SHA256 = 'cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7'
CROP = (165, 12, 417, 312)  # manually selected approximate cup region
SIZE = 512
REPEATS = 21


def load_photo(path):
    with Path(path).open('rb') as stream:
        data = stream.read(500001)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('PHOTO_DIGEST_MISMATCH')
    with Image.open(io.BytesIO(data)) as image:
        if image.size != (600, 400) or image.format != 'PNG':
            raise ValueError('PHOTO_FORMAT_MISMATCH')
        return image.convert('RGB').crop(CROP).resize((128, 152), Image.Resampling.BOX)


def sample(patch, dx=0, dy=0):
    w, h = patch.size
    x, y = 174-w//2+dx, 206-h//2+dy
    box = [x/SIZE, y/SIZE, (x+w)/SIZE, (y+h)/SIZE]
    frame = Image.new('RGB', (SIZE, SIZE))
    frame.paste(patch, (x, y))
    # Surrogate receipt for laboratory geometry contract; no model actually called.
    receipt = {'schema':'brainnet.object_candidates.v1', 'model':'YOLOX-Nano-COCO-416-raw',
               'status':'CANDIDATES', 'model_calls':1, 'preprocessing_profile':'bgr_raw_v1',
               'candidates':[{'class_id':41,'box':box}], 'semantic_verified':False,
               'action_authorized':False}
    return receipt, frame


def cases(patch):
    def occluded(n):
        image = patch.copy()
        image.paste((0,0,0),(0,0,n,image.height))
        return image
    return {
        'unchanged':sample(patch),
        'brightness_0.9':sample(ImageEnhance.Brightness(patch).enhance(.9)),
        'brightness_0.7':sample(ImageEnhance.Brightness(patch).enhance(.7)),
        'brightness_1.2':sample(ImageEnhance.Brightness(patch).enhance(1.2)),
        'contrast_0.7':sample(ImageEnhance.Contrast(patch).enhance(.7)),
        'rotation_15deg':sample(patch.rotate(15,Image.Resampling.BICUBIC)),
        'rotation_90deg':sample(patch.rotate(90,Image.Resampling.BICUBIC)),
        'scale_0.75':sample(patch.resize((96,114),Image.Resampling.BOX)),
        'scale_1.25':sample(patch.resize((160,190),Image.Resampling.BICUBIC)),
        'occlusion_10pct':sample(occluded(13)),
        'occlusion_25pct':sample(occluded(32)),
        'translation_60px':sample(patch,dx=60),
        'translation_130px':sample(patch,dx=130),
    }


def run(path):
    patch = load_photo(path)
    previous = sample(patch)
    kwargs = dict(previous_scope='photo-fixture', current_scope='photo-fixture',
                  previous_at=1., current_at=1.25)
    rows = []
    times = {arm:[] for arm in ('iou_unique','global_rgb','spatial_rgb')}
    for name,current in cases(patch).items():
        def invoke(arm):
            if arm == 'iou_unique':
                return associate_object_samples(previous[0],current[0],**kwargs)
            return compare_appearance(previous[0],current[0],previous[1],current[1],
                                      authorized=True,spatial=arm=='spatial_rgb',**kwargs)
        row = {'case':name}
        for arm in times:
            result = invoke(arm)  # warm-up, excluded from timing
            if result['status'] != 'COMPARED' or result['identity_verified'] or result['action_authorized']:
                raise ValueError('UNEXPECTED_RECEIPT')
            row[arm] = bool(result['associations'])
        # Interleave methods to reduce systematic timing bias.
        for i in range(REPEATS):
            order = list(times)
            order = order[i%3:]+order[:i%3]
            for arm in order:
                started = time.perf_counter_ns()
                result = invoke(arm)
                times[arm].append((time.perf_counter_ns()-started)/1e6)
                if bool(result['associations']) != row[arm]:
                    raise ValueError('NONDETERMINISTIC_ASSOCIATION')
        rows.append(row)
    totals = {}
    for arm, durations in times.items():
        ordered = sorted(durations)
        hits = sum(row[arm] for row in rows)
        totals[arm] = {'links_recovered':hits,'expected_links':len(rows),
                       'omitted_links':len(rows)-hits,'samples':len(durations),
                       'median_ms':statistics.median(durations),
                       'p95_ms':ordered[(95*len(ordered)+99)//100-1]}
    return {'schema':'brainnet.k05d7.photo_transform_diagnostic.v1',
            'photo_sha256':SHA256,'crop':CROP,'rows':rows,'totals':totals,
            'python':platform.python_version(),'pillow':pillow_version,
            'platform':platform.platform(),'repeats':REPEATS,
            'real_detector_calls':0,'real_video_decoded':False,'negative_pairs':0,
            'natural_photo_count':1,'transforms_synthetic':True,
            'production_promoted':False,'action_authorized':False}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python lab_r01_appearance_photo.py /path/to/coffee.png')
    print(json.dumps(run(sys.argv[1]),indent=2,allow_nan=False))
