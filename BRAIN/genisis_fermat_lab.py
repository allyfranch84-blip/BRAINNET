"""GENESIS: controlled silhouette learning, equal sample-budget ablation.
Synthetic isolated objects on uniform background. Not a photo recognizer.
No screen capture, models, motor authority, or operational memory.
"""
import math
import time
import numpy as np
from PIL import Image, ImageDraw

LABELS = ("triangle", "square", "ellipse", "cross", "ring")


def make_image(rng, label):
    image = Image.new("RGB", (128, 128), (20, 24, 28))
    draw = ImageDraw.Draw(image)
    cx, cy = rng.uniform(50, 78, 2)
    scale = rng.uniform(23, 43)
    angle = rng.uniform(0, 2*math.pi)
    color = tuple(int(x) for x in rng.integers(90, 256, 3))
    if label == "triangle":
        points = [(math.cos(a), math.sin(a)) for a in np.arange(3)*2*math.pi/3]
    elif label == "square":
        points = [(-.7,-.7),(.7,-.7),(.7,.7),(-.7,.7)]
    elif label in ("ellipse", "ring"):
        points = [(math.cos(a), (.55 if label == "ellipse" else 1)*math.sin(a))
                  for a in np.arange(96)*2*math.pi/96]
    else:
        points = [(-.3,-1),(.3,-1),(.3,-.3),(1,-.3),(1,.3),(.3,.3),
                  (.3,1),(-.3,1),(-.3,.3),(-1,.3),(-1,-.3),(-.3,-.3)]
    c, s = math.cos(angle), math.sin(angle)
    draw.polygon([(cx+scale*(c*x-s*y),cy+scale*(s*x+c*y)) for x,y in points], fill=color)
    if label == "ring":
        r = scale*.52
        draw.ellipse((cx-r,cy-r,cx+r,cy+r), fill=(20,24,28))
    return image


def normalize(image):
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    mask = np.max(np.abs(rgb-rgb[0,0]), axis=2) > 35
    y, x = np.nonzero(mask)
    if len(x) < 12:
        raise ValueError("no isolated foreground")
    cx, cy = x.mean(), y.mean()
    radius = max(1., np.sqrt((x-cx)**2+(y-cy)**2).max())
    return mask, cx, cy, radius


def positions(method, n):
    if method == "fermat":
        k = np.arange(n)
        r = np.sqrt((k+.5)/n)
        theta = k*math.pi*(3-math.sqrt(5))
        return np.stack((r*np.cos(theta), r*np.sin(theta)), axis=1)
    if method == "random":
        rng = np.random.default_rng(123)
        r = np.sqrt(rng.random(n))
        theta = rng.uniform(0, 2*math.pi, n)
        return np.stack((r*np.cos(theta), r*np.sin(theta)), axis=1)
    if method == "grid":
        axis = np.linspace(-1, 1, 2*math.ceil(math.sqrt(n))+1)
        points = np.array([(x,y) for x in axis for y in axis if x*x+y*y <= 1])
        # Evenly subsample the disk lattice to exactly n points.
        return points[np.linspace(0,len(points)-1,n,dtype=int)]
    raise ValueError("unknown method")


def descriptor(state, points):
    mask, cx, cy, radius = state
    x = np.rint(cx+radius*points[:,0]).astype(int)
    y = np.rint(cy+radius*points[:,1]).astype(int)
    return mask[y.clip(0,mask.shape[0]-1),x.clip(0,mask.shape[1]-1)]


def corpus(seed, count):
    rng = np.random.default_rng(seed)
    return [(label, normalize(make_image(rng,label))) for label in LABELS for _ in range(count)]


def run():
    train, test = corpus(41, 12), corpus(91, 100)
    report = []
    for n in (32, 64, 128, 256):
        for method in ("fermat", "grid", "random"):
            pts = positions(method,n)
            templates = np.array([descriptor(s,pts) for _,s in train])
            labels = np.array([k for k,_ in train])
            start = time.perf_counter()
            correct = abstained = wrong = 0
            for label, state in test:
                d = np.count_nonzero(templates != descriptor(state,pts),axis=1)
                best = set(labels[d == d.min()])
                if len(best) != 1:
                    abstained += 1
                elif label in best:
                    correct += 1
                else:
                    wrong += 1
            report.append(dict(method=method, samples=n, correct=correct,
                               wrong=wrong, abstained=abstained,
                               elapsed_ms=round((time.perf_counter()-start)*1000,2)))
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run(),indent=2))
