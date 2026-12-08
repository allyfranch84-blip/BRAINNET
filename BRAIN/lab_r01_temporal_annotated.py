"""K05d.3: optional annotation-only replay of two public MOT15 fixtures.

No pixels, inference, identification of people, camera or operational authority.
Surrogate receipts represent reference boxes, not real detector outputs.
Reports aggregate pairwise association only, not full MOT/IDF1 metrics.
"""
import hashlib
import json
import math
import sys
from urllib.request import urlopen

from lab_r01_temporal_replay import nearest
from visual_temporal import associate_object_samples
from visual_detection_evaluation import evaluate_association

REVISION = "e79491ec8f0b8c86fda947fbaaa824c66ab2a991"
BASE = ("https://raw.githubusercontent.com/open-mmlab/mmtracking/" + REVISION
        + "/tests/data/demo_MOT15_data/train/")
SPECS = (("TUD-Campus", 71, "182d09a1683b0e87349b00661d9cdcc1ffaf39df"),
         ("TUD-Stadtmitte", 179, "c3bd759ab1f75943e199b0792fa5bd804e353973"))
WIDTH, HEIGHT, FPS = 640, 480, 25
STRIDES = (1, 5, 10)


def load_annotations(name, n, digest):
    with urlopen(BASE + name + "/gt/gt.txt", timeout=20) as response:
        data = response.read(65537)
    if not data or len(data) > 65536:
        raise ValueError("ANNOTATION_SIZE")
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if blob != digest:
        raise ValueError("ANNOTATION_BLOB_MISMATCH")
    frames = [[] for _ in range(n)]
    clipped = excluded = 0
    for line in data.decode("ascii").splitlines():
        fields = [float(v) for v in line.split(",")]
        if len(fields) != 10 or not all(math.isfinite(v) for v in fields):
            raise ValueError("ANNOTATION_ROW")
        f, instance, x, y, w, h, confidence = fields[:7]
        if (not f.is_integer() or not 1 <= f <= n or not instance.is_integer()
                or instance < 1 or confidence != 1 or w <= 0 or h <= 0):
            raise ValueError("ANNOTATION_ROW")
        i = int(f)-1
        original = (x, y, x+w, y+h)
        box = tuple(max(0., min(v, limit)) for v, limit in zip(
            original, (WIDTH, HEIGHT, WIDTH, HEIGHT)))
        if box[2] <= box[0] or box[3] <= box[1]:
            excluded += 1
            continue
        clipped += box != original
        ident = str(int(instance))
        if any(ident == prior for prior, _ in frames[i]):
            raise ValueError("DUPLICATE_INSTANCE_ID")
        frames[i].append((ident, [v/limit for v, limit in zip(
            box, (WIDTH, HEIGHT, WIDTH, HEIGHT))]))
    if any(len(f) > 12 for f in frames):
        raise ValueError("CANDIDATE_CAPACITY")
    return frames, clipped, excluded


def surrogate(frame):
    # No real YOLOX call: input adapter for the laboratory association contract.
    return {"schema": "brainnet.object_candidates.v1",
            "model": "YOLOX-Nano-COCO-416-raw",
            "status": "CANDIDATES" if frame else "EMPTY_SAMPLE",
            "model_calls": 1, "preprocessing_profile": "bgr_raw_v1",
            "semantic_verified": False, "action_authorized": False,
            "candidates": [{"class_id": 0, "box": box} for _, box in frame]}


def compare_sequence(name, frames):
    reports = []
    for stride in STRIDES:
        totals = {arm: dict(tp=0, fp=0, fn=0) for arm in ("iou_unique", "nearest_center")}
        for i in range(len(frames)-stride):
            a, b = frames[i], frames[i+stride]
            ra, rb = surrogate(a), surrogate(b)
            gate = associate_object_samples(ra, rb, previous_scope=name,
                current_scope=name, previous_at=i/FPS, current_at=(i+stride)/FPS)
            if gate["status"] != "COMPARED":
                raise ValueError("UNEXPECTED_GATE_" + gate["status"])
            control = nearest(ra["candidates"], rb["candidates"], gate)
            for arm, receipt in (("iou_unique", gate), ("nearest_center", control)):
                result = evaluate_association(receipt, [ident for ident, _ in a],
                                              [ident for ident, _ in b])
                for k in totals[arm]:
                    totals[arm][k] += result[k]
        reports.append({"stride": stride, "pairs": len(frames)-stride, **totals})
    return reports


def main():
    if len(sys.argv) != 1:
        raise SystemExit("No user data or optional network destinations accepted")
    rows = []
    for name, n, blob in SPECS:
        frames, clipped, excluded = load_annotations(name, n, blob)
        rows.append({"sequence": name, "source_blob": blob, "frames": n,
                     "annotation_count": sum(map(len, frames)), "clipped": clipped,
                     "excluded": excluded, "strides": compare_sequence(name, frames)})
    print(json.dumps({"schema": "brainnet.k05d3.annotation_replay.v1",
                      "source_revision": REVISION, "sequences": rows,
                      "real_detector_calls": 0, "annotation_truth_verified": False,
                      "real_video_decoded": False, "production_promoted": False,
                      "action_authorized": False}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
