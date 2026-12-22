"""Geometry-only abstraction of validated scene primitives, not object recognition."""
import math
from time import perf_counter
import numpy as np
from visual_scene import validate_scene


def _noop():
    pass


def normalized_geometry(scene):
    """Ignore labels/color; preserve visible primitive type, order and direction.

    Normalize a single positive uniform scale and translation using the
    bounding control points (not a measured raster or curve extremum).
    """
    rows = []
    for row in validate_scene(scene)['shapes']:
        kind = row[0]
        if kind == 'text' or row[-1] == 'none':
            continue
        if kind in ('rect', 'ellipse'):
            _, x, y, w, h, _ = row
            coords = (x, y, x+w, y+h)
        else:
            coords = tuple(row[1:-1])
        rows.append((kind, coords))
    xs = [x for _, p in rows for x in p[::2]]
    ys = [y for _, p in rows for y in p[1::2]]
    left, top = min(xs), min(ys)
    scale = max(max(xs)-left, max(ys)-top)
    if scale <= 1e-9:
        raise ValueError('DEGENERATE_VISUAL_GEOMETRY')
    return tuple((kind, tuple((v-(left if i%2==0 else top))/scale
                              for i,v in enumerate(p))) for kind,p in rows)


def _encode(rows, engine, check):
    dim = getattr(engine, 'dim', None)
    if type(dim) is not int or not 128 <= dim <= 16384:
        raise ValueError('INVALID_VISUAL_FHRR_DIMENSION')
    acc = np.zeros(dim, dtype=np.complex64)
    for i,(kind, coords) in enumerate(rows):
        # Two bounded features per primitive, independent seeds per slot.
        key = 'visual-r3b:'+str(i)+':'+kind
        bins = ','.join(str(round(v*64)) for v in coords)
        for label in (key, key+':'+bins):
            check()
            vector = np.asarray(engine.generate_vector(label),dtype=np.complex64)
            if vector.shape != (dim,) or not np.isfinite(vector).all() or not np.allclose(np.abs(vector),1,atol=1e-4):
                raise ValueError('INVALID_VISUAL_FHRR_VECTOR')
            acc += vector
    acc[np.abs(acc)<1e-12] = 1
    check()
    return np.exp(1j*np.angle(acc)).astype(np.complex64)


def encode_observed_candidates(rows,engine,*,check=_noop):
    """Compact bounded scene proposals using the existing FHRR engine.
    Position-sensitive; no semantic claims or cleanup-memory registration."""
    if not 1<=len(rows)<=28:raise ValueError('INVALID_OBSERVED_CANDIDATES')
    ordered=sorted((r['source']+':'+r['kind'],tuple(r['box'])) for r in rows)
    base = _encode(ordered,engine,check)
    # Bind only unique, overlapping geometry/object proposals. Preserve the
    # original scene vector and use the same engine, with bounded influence.
    from genesis_scene import _iou
    edges = [(g,o) for g in rows for o in rows
             if g['source']=='CPU_GEOMETRY' and o['source']=='YOLOX'
             and _iou(g['box'],o['box'])>=.5]
    pairs = [(g,o) for g,o in edges
             if sum(x is g for x,y in edges)==1
             and sum(y is o for x,y in edges)==1]
    if not pairs:
        return base
    relation_rows = sorted(('relation:'+g['kind']+':'+o['kind'],tuple(o['box']))
                           for g,o in pairs)
    relation = _encode(relation_rows,engine,check)
    check()
    return np.exp(1j*np.angle(base+.35*relation)).astype(np.complex64)

def compare_geometry(first, second, engine, *, check=_noop):
    """Similarity is a hint. Exact normalized comparison is an independent gate."""
    started = perf_counter()
    check()
    a,b = normalized_geometry(first),normalized_geometry(second)
    same = len(a)==len(b) and all(k==l and len(p)==len(q) and
        all(math.isclose(x,y,rel_tol=0,abs_tol=1e-6) for x,y in zip(p,q))
        for (k,p),(l,q) in zip(a,b))
    va,vb = _encode(a,engine,check),_encode(b,engine,check)
    score = float(np.real(np.vdot(va,vb))/engine.dim)
    check()
    return {'schema':'brainnet.visual.geometry.v1','status':'COMPARED',
            'normalized_match':same,'similarity':max(-1.0,min(1.0,score)),
            'first_primitives':len(a),'second_primitives':len(b),
            'dimension':engine.dim,'bundle_payload_bytes':va.nbytes+vb.nbytes,
            'elapsed_ms':round((perf_counter()-started)*1000,3),
            'comparison_scope':'ORDERED_VISIBLE_PRIMITIVES_TRANSLATION_UNIFORM_SCALE',
            'facts_verified':False,'memory_written':False,'action_authorized':False}


def compare_geometry_command(text, engine, *, check=_noop):
    """Explicit user-supplied scenes, without inference or external reads."""
    import json
    if not isinstance(text,str) or len(text)>24000:
        raise ValueError('VISUAL_COMPARE_SIZE')
    parts=text.strip().split(None,2)
    if len(parts)!=3 or [s.casefold() for s in parts[:2]]!=['/visual','comparar']:
        raise ValueError('Use /visual comparar {"first": cena1, "second": cena2}')
    check()
    try:
        data=json.loads(parts[2])
    except json.JSONDecodeError as exc:
        raise ValueError('VISUAL_COMPARE_INVALID_JSON') from exc
    if not isinstance(data,dict) or set(data)!={'first','second'}:
        raise ValueError('VISUAL_COMPARE_EXPECTED_FIRST_SECOND')
    return compare_geometry(data['first'],data['second'],engine,check=check)
