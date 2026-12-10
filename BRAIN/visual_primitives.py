"""Bounded procedural visual macros. Compile to the existing v1 line ABI.
No dynamic execution, external files, inference or memory writes.
"""
import math

W, H = 1000, 700
KINDS = ('polyline', 'polygon', 'arc', 'wave')
COLORS = ('blue','teal','purple','orange','green','red','gray','ink')
MAX_SEGMENTS = 48


def _num(value, lo, hi):
    if type(value) not in (int, float) or not lo <= value <= hi or not math.isfinite(value):
        raise ValueError('INVALID_MACRO_NUMBER')
    return value


def _point(point):
    if not isinstance(point, list) or len(point) != 2:
        raise ValueError('INVALID_MACRO_POINT')
    return [_num(point[0], 0, W), _num(point[1], 0, H)]


def _segments(value):
    if type(value) is not int or not 2 <= value <= MAX_SEGMENTS:
        raise ValueError('INVALID_MACRO_SEGMENTS')
    return value


def expand_visual_macro(shape):
    """Pure compiler; no arbitrary expressions or code. Output is legacy v1 lines."""
    if not isinstance(shape, dict) or shape.get('kind') not in KINDS:
        raise ValueError('UNSUPPORTED_MACRO')
    kind = shape['kind']
    color = shape.get('color')
    if color not in COLORS:
        raise ValueError('INVALID_MACRO_COLOR')
    fields = {'polyline': {'points'}, 'polygon': {'points'},
              'arc': {'center','radius','start','sweep','segments'},
              'wave': {'x','y','width','amplitude','cycles','phase','segments'}}[kind]
    if set(shape) != fields | {'kind','color'}:
        raise ValueError('INVALID_MACRO_FIELDS')
    if kind in ('polyline','polygon'):
        raw = shape['points']
        if not isinstance(raw,list) or not (3 if kind=='polygon' else 2) <= len(raw) <= (MAX_SEGMENTS if kind=='polygon' else MAX_SEGMENTS+1):
            raise ValueError('INVALID_MACRO_POINT_COUNT')
        points = [_point(p) for p in raw]
        if kind == 'polygon':
            if len({tuple(p) for p in points}) < 3 or abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(points,points[1:]+points[:1]))) < 1e-9:
                raise ValueError('DEGENERATE_MACRO_POLYGON')
            points.append(points[0])
    elif kind == 'arc':
        cx,cy = _point(shape['center'])
        radius = _num(shape['radius'], 1, min(cx,W-cx,cy,H-cy))
        start = _num(shape['start'], -360, 360)
        sweep = _num(shape['sweep'], -360, 360)
        if sweep == 0: raise ValueError('DEGENERATE_MACRO_ARC')
        count = _segments(shape['segments'])
        if count < math.ceil(abs(sweep)/45): raise ValueError('MACRO_ARC_UNDERSAMPLED')
        points = [[cx+radius*math.cos(math.radians(start+sweep*i/count)),
                   cy+radius*math.sin(math.radians(start+sweep*i/count))] for i in range(count+1)]
    else:
        x = _num(shape['x'], 0, W)
        y = _num(shape['y'], 0, H)
        width = _num(shape['width'], 1, W-x)
        amp = _num(shape['amplitude'], 1, min(y,H-y))
        cycles = _num(shape['cycles'], .25, 6)
        phase = math.radians(_num(shape['phase'], -360, 360))
        count = _segments(shape['segments'])
        if count < math.ceil(8*cycles): raise ValueError('MACRO_WAVE_UNDERSAMPLED')
        points = [[x+width*i/count, y-amp*math.sin(2*math.pi*cycles*i/count+phase)] for i in range(count+1)]
    # Revalidate generated endpoints; do not hide invalid geometry by clamping.
    points = [_point(p) for p in points]
    if any(a == b for a,b in zip(points,points[1:])):
        raise ValueError('DEGENERATE_MACRO_SEGMENT')
    return [['line',*a,*b,color] for a,b in zip(points,points[1:])]


def macro_schemas():
    def num(lo,hi): return {'type':'number','minimum':lo,'maximum':hi}
    point = {'type':'array','items':num(0,W),'minItems':2,'maxItems':2}
    seg = {'type':'integer','minimum':2,'maximum':MAX_SEGMENTS}
    def obj(kind, fields):
        p = {'kind':{'type':'string','enum':[kind]},'color':{'type':'string','enum':list(COLORS)},**fields}
        return {'type':'object','properties':p,'required':list(p),'additionalProperties':False}
    return [obj('polyline',{'points':{'type':'array','items':point,'minItems':2,'maxItems':49}}),
            obj('polygon',{'points':{'type':'array','items':point,'minItems':3,'maxItems':48}}),
            obj('arc',{'center':point,'radius':num(1,350),'start':num(-360,360),'sweep':num(-360,360),'segments':seg}),
            obj('wave',{'x':num(0,W),'y':num(0,H),'width':num(1,W),'amplitude':num(1,350),'cycles':num(.25,6),'phase':num(-360,360),'segments':seg})]


MACRO_PROMPT = ('Somente em scene, também use macros procedurais: polyline/polygon usam points (lista de pares [x,y]); '
    'arc usa center [x,y], radius, start e sweep em graus, segments; '
    'wave usa x,y,width,amplitude,cycles,phase em graus,segments. Todas usam kind e color. '
    'De 2 a 48 segmentos; wave exige pelo menos 8 por ciclo, arc pelo menos 1 por 45 graus. '
    'A soma das linhas expandidas e demais primitivas não pode exceder 64. '
    'Use macros para evitar listar dezenas de coordenadas. São ilustrações geométricas, não medições. ')
