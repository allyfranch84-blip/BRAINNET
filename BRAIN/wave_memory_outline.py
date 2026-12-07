"""Project validated controlled-scene contours into the existing scene ABI.
No raw raster, arbitrary markup, color reconstruction or inferred geometry.
"""
from episode_multimodal import _scene_valid
from visual_scene import validate_scene, MAX_SHAPES, W, H


def memory_outline(scene):
    if not _scene_valid(scene) or not scene['parts']:
        return None
    w,h=scene['size']
    scale=min((W-40)/w,(H-40)/h)
    ox,oy=(W-w*scale)/2,(H-h*scale)/2
    shapes=[]
    def segment(a,b):
        if len(shapes)>=MAX_SHAPES:
            raise ValueError('OUTLINE_LIMIT')
        shapes.append(['line',ox+a[0]*scale,oy+a[1]*scale,
                       ox+b[0]*scale,oy+b[1]*scale,'gray'])
    try:
        for part in scene['parts']:
            for contour in part['contours']:
                if len(contour)<2 or len({tuple(p) for p in contour})<2:
                    return None
                for a,b in zip(contour,contour[1:]):
                    if a!=b: segment(a,b)
                if len(contour)>2 and contour[-1]!=contour[0]:
                    segment(contour[-1],contour[0])
        return validate_scene({'version':1,'type':'scene',
            'title':'Contornos de memória reconstruída — não é captura original',
            'shapes':shapes})
    except (ValueError,TypeError,KeyError):
        return None
