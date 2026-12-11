import cv2
import numpy as np
from visual_shape_candidates import shape_candidates

def test_square_inside_larger_border_and_rectangle():
    gray=np.full((240,320),255,np.uint8)
    cv2.rectangle(gray,(8,8),(310,230),0,2)
    cv2.rectangle(gray,(55,55),(120,120),0,2)
    cv2.rectangle(gray,(170,55),(280,110),0,2)
    rows=shape_candidates(gray)
    assert any(r['kind']=='square' and .15<r['box'][0]<.2 for r in rows)
    assert any(r['kind']=='rectangle' and .5<r['box'][0]<.6 for r in rows)

def test_empty_and_diagonal_not_square():
    gray=np.full((120,120),255,np.uint8)
    assert shape_candidates(gray)==[]
    cv2.line(gray,(15,15),(105,105),0,2)
    assert not any(r['kind']=='square' for r in shape_candidates(gray))
