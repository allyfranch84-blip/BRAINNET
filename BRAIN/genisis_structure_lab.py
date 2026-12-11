"""Learn discrete geometric signatures from pixels; synthetic lab only."""
from collections import defaultdict, Counter
import cv2
import numpy as np
from PIL import Image, ImageDraw
from genisis_fermat_lab import corpus, normalize


def structural(state):
    mask = state[0].astype(np.uint8)
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return None
    h = hierarchy[0]
    external = [i for i, v in enumerate(h) if v[3] < 0]
    if len(external) != 1:
        return None
    i = external[0]
    c = contours[i]
    holes = sum(int(v[3] == i) for v in h)
    peri = cv2.arcLength(c, True)
    poly = cv2.approxPolyDP(c, .025*peri, True)
    return holes, len(poly), bool(cv2.isContourConvex(poly))


def run():
    table = defaultdict(set)
    for label, state in corpus(41, 12):
        table[structural(state)].add(label)
    counts = Counter()
    for label, state in corpus(91, 100):
        candidates = table.get(structural(state), set())
        counts["abstain" if len(candidates) != 1 else
               "correct" if label in candidates else "wrong"] += 1
    unknown = {}
    for name in ("rectangle", "disk", "star"):
        image = Image.new("RGB", (128,128), (20,24,28))
        draw = ImageDraw.Draw(image)
        if name == "rectangle":
            draw.rectangle((30,45,98,83), fill="white")
        elif name == "disk":
            draw.ellipse((30,30,98,98), fill="white")
        else:
            a = np.arange(10)*np.pi/5
            r = np.where(np.arange(10)%2 == 0, 36, 16)
            draw.polygon(list(zip(64+r*np.cos(a),64+r*np.sin(a))), fill="white")
        unknown[name] = sorted(table.get(structural(normalize(image)), set()))
    return {"signatures": {str(k): sorted(v) for k,v in table.items()},
            "known": dict(counts), "unknown_candidates": unknown}


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
