"""K05d.4: laboratory-only appearance comparison of supplied object frames.
No capture, persistent descriptors, person re-identification or authority.
"""
import math
from PIL import Image, ImageChops
from visual_temporal import associate_object_samples

# COCO contiguous indices: bottle, cup, bowl, chair, couch, laptop,
# mouse, keyboard, book. Restricted initial laboratory vocabulary.
CLASSES = frozenset((39, 41, 45, 56, 57, 63, 64, 66, 73))


_R_LUT = tuple((v//64)*16 for v in range(256))
_G_LUT = tuple((v//64)*4 for v in range(256))
_B_LUT = tuple(v//64 for v in range(256))


def _descriptor(frame, box, *, spatial=False):
    w, h = frame.size
    x, y, X, Y = box
    roi = (math.floor(x*w), math.floor(y*h), math.ceil(X*w), math.ceil(Y*h))
    if min(roi[2]-roi[0], roi[3]-roi[1]) < 8:
        return None
    reduced = frame.crop(roi).convert('RGB').resize((32, 32), Image.Resampling.BOX)
    # Quantize each channel in Pillow's native loops. The summed L-mode
    # code is in [0,63], so ImageChops.add cannot saturate.
    r, g, b = reduced.split()
    code = ImageChops.add(ImageChops.add(r.point(_R_LUT), g.point(_G_LUT)), b.point(_B_LUT))
    if not spatial:
        return code.histogram()[:64]
    counts = []
    for y in (0, 16):
        for x in (0, 16):
            counts.extend(code.crop((x, y, x+16, y+16)).histogram()[:64])
    return counts


def compare_appearance(previous, current, previous_frame, current_frame, *,
                       previous_scope, current_scope, previous_at, current_at,
                       authorized=False, spatial=False):
    """Fixed thresholds for a synthetic laboratory ablation, not confidence.

    Caller must attest the receipts belong to these frames and scope and keep
    both frames unchanged during this call. No
    association across invalid frames, unknown classes or ambiguous candidates.
    The result uses the existing pairwise receipt, with no raw descriptors.
    """
    def rejected(status):
        return {'schema':'brainnet.visual.association.v1', 'status':status,
                'associations':[], 'identity_verified':False,
                'semantic_verified':False, 'action_authorized':False}

    if authorized is not True:
        return rejected('AUTHORIZATION_REQUIRED')
    if type(spatial) is not bool:
        return rejected('INVALID_APPEARANCE_MODE')
    gate = associate_object_samples(previous, current, previous_scope=previous_scope,
        current_scope=current_scope, previous_at=previous_at, current_at=current_at)
    if gate['status'] != 'COMPARED':
        return gate
    if (not all(isinstance(f,Image.Image) and 0 < f.width*f.height <= 8400000
                for f in (previous_frame,current_frame))
            or previous_frame.size != current_frame.size):
        return rejected('FRAME_MISMATCH')
    a,b = previous['candidates'],current['candidates']
    def descriptors(frame, rows):
        # Call-local and frame-local reuse only. The caller must keep frames
        # unchanged during comparison; no cache survives this invocation.
        cache, output = {}, {}
        for i, row in enumerate(rows):
            if row['class_id'] not in CLASSES:
                continue
            box = tuple(row['box'])
            if box not in cache:
                cache[box] = _descriptor(frame, box, spatial=spatial)
            output[i] = cache[box]
        return output
    try:
        da = descriptors(previous_frame, a)
        db = descriptors(current_frame, b)
    except (OSError, ValueError, TypeError):
        return rejected('APPEARANCE_UNAVAILABLE')
    def center(row):
        x,y,X,Y = row['box']
        return ((x+X)/2,(y+Y)/2)
    edges = {}
    for i,p in da.items():
        for j,q in db.items():
            if (p is None or q is None or a[i]['class_id'] != b[j]['class_id']
                    or math.dist(center(a[i]),center(b[j])) > .2):
                continue
            similarity = sum(min(x,y) for x,y in zip(p,q))/1024
            if similarity >= .85:
                edges[i,j] = similarity
    links = [{'previous_index':i,'current_index':j,'class_id':a[i]['class_id'],
              'appearance_overlap':s} for (i,j),s in edges.items()
             if sum(p==i for p,q in edges)==1 and sum(q==j for p,q in edges)==1]
    used_a = {r['previous_index'] for r in links}
    used_b = {r['current_index'] for r in links}
    # The IoU threshold belongs to the validation baseline, not this arm.
    gate.pop('iou_threshold', None)
    return dict(gate, associations=links,
                previous_unassociated=[i for i in range(len(a)) if i not in used_a],
                current_unassociated=[j for j in range(len(b)) if j not in used_b],
                ambiguous_previous=sorted({i for i,j in edges}-used_a),
                ambiguous_current=sorted({j for i,j in edges}-used_b),
                appearance_method=('rgb64_grid2x2_intersection_v1' if spatial
                                   else 'rgb64_histogram_intersection_v1'),
                appearance_threshold=.85, center_distance_limit=.2,
                appearance_previous_eligible=sum(v is not None for v in da.values()),
                appearance_current_eligible=sum(v is not None for v in db.values()),
                descriptor_persisted=False, frame_provenance_verified=False)
