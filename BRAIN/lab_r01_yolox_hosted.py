"""One-shot public YOLOX compatibility pilot; no screen capture or live kernel."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
import time
from urllib.request import urlopen

import cv2
import numpy as np
import onnx
from PIL import Image
import visual_object_detector as detector

WEIGHT_URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx"
WEIGHT_SHA = "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d"
IMAGE_URL = "https://raw.githubusercontent.com/Megvii-BaseDetection/YOLOX/e1052df71842031413f6030723c3607b839c80ce/assets/dog.jpg"
IMAGE_BLOB = "77b0381222eaed50867643f4166092c781e56d5b"


def download(url, cap):
    with urlopen(url, timeout=45) as response:
        data = response.read(cap + 1)
    if not data or len(data) > cap:
        raise ValueError("DOWNLOAD_SIZE")
    return data


def reference_input(image, profile):
    # Independent reference: OpenCV resize, upper-left letterbox and
    # channel normalization specified by the tag's ONNX demo.
    w, h = image.size
    scale = min(416 / w, 416 / h)
    extent = max(1, int(w * scale)), max(1, int(h * scale))
    padded = np.full((416, 416, 3), 114, dtype=np.uint8)
    padded[:extent[1], :extent[0]] = cv2.resize(
        np.asarray(image.convert("RGB"))[:, :, ::-1], extent,
        interpolation=cv2.INTER_LINEAR)
    if profile == "rgb_imagenet_v1":
        padded = (padded[:, :, ::-1].astype(np.float64) / 255
                  - [.485, .456, .406]) / [.229, .224, .225]
    return padded.transpose(2, 0, 1)[None].astype(np.float32), extent


def reference_rows(raw, extent):
    # Raw-head coordinate formula as in official demo_postprocess.
    xy, stride = [], []
    for step in (8, 16, 32):
        gx, gy = np.meshgrid(np.arange(416 // step), np.arange(416 // step))
        xy.append(np.stack((gx, gy), axis=-1).reshape(-1, 2))
        stride.append(np.full((gx.size, 1), step))
    a = raw[0].astype(np.float64)
    stride = np.concatenate(stride)
    centers = (a[:, :2] + np.concatenate(xy)) * stride
    sizes = np.exp(np.clip(a[:, 2:4], -12, 8)) * stride
    boxes = np.concatenate((centers - sizes / 2, centers + sizes / 2), axis=1)
    scale = np.array([*extent, *extent], dtype=np.float64)
    boxes = np.clip(boxes / scale, 0, 1)
    classes = np.argmax(a[:, 5:], axis=1)
    scores = a[:, 4] * a[np.arange(len(a)), classes + 5]
    return boxes, classes, scores


def run_profile(image, path, profile):
    reference, ref_extent = reference_input(image, profile)
    blob, extent = detector.prepare(image, profile=profile)
    delta = float(np.max(np.abs(reference - blob)))
    if extent != ref_extent or delta > 1e-6:
        raise ValueError("PREPROCESS_REFERENCE_MISMATCH")
    net = detector._load(str(path), WEIGHT_SHA)
    started = time.perf_counter()
    net.setInput(blob)
    raw = net.forward()
    forward_s = time.perf_counter() - started
    candidates = detector.decode(raw, extent)
    boxes, classes, scores = reference_rows(raw, extent)
    # No claim of identical NMS policies: each retained box must correspond
    # to a raw anchor with matching class, score and rounded geometry.
    matches = []
    for c in candidates:
        mask = (classes == c["class_id"]) & (np.abs(scores - c["score"]) <= 0.000051)
        error = np.max(np.abs(boxes - np.array(c["box"])), axis=1)
        matches.append(bool(np.any(mask & (error <= 0.000051))))
    if not all(matches):
        raise ValueError("DECODE_REFERENCE_MISMATCH")
    started = time.perf_counter()
    receipt = detector.detect_configured(image, profile=profile)
    elapsed = time.perf_counter() - started
    if receipt["status"] not in ("CANDIDATES", "EMPTY_SAMPLE") or receipt["model_calls"] != 1:
        raise ValueError("ADAPTER_FORWARD_FAILED")
    if receipt["candidates"] != candidates or receipt["preprocessing_profile"] != profile:
        raise ValueError("ADAPTER_RESULT_MISMATCH")
    return {"profile": profile, "extent": list(extent), "reference_input_max_abs_error": delta,
            "raw_shape": list(raw.shape), "reference_retained_boxes_matched": sum(matches),
            "candidate_count": len(candidates), "candidates": candidates,
            "forward_seconds": forward_s, "adapter_seconds": elapsed,
            "adapter_receipt": receipt, "accuracy_measured": False}


def main():
    if os.environ.get("RUNNER_OS") != "Linux" or len(sys.argv) != 2:
        raise SystemExit("Hosted Linux lab only; output path required")
    cv2.setNumThreads(2)
    with tempfile.TemporaryDirectory(prefix="r01-yolox-") as td:
        started = time.perf_counter()
        weights = download(WEIGHT_URL, 16*1024*1024)
        if len(weights) != 3659407 or hashlib.sha256(weights).hexdigest() != WEIGHT_SHA:
            raise ValueError("WEIGHT_NOT_SAME_AS_CODEX")
        data = download(IMAGE_URL, 1024*1024)
        if hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() != IMAGE_BLOB:
            raise ValueError("IMAGE_BLOB_MISMATCH")
        download_s = time.perf_counter() - started
        path = Path(td) / "yolox_nano.onnx"
        path.write_bytes(weights)
        image_path = Path(td) / "dog.jpg"
        image_path.write_bytes(data)
        graph = onnx.load_model(str(path), load_external_data=False)
        if any(t.data_location == onnx.TensorProto.EXTERNAL or t.external_data
               for t in graph.graph.initializer):
            raise ValueError("EXTERNAL_WEIGHTS_NOT_ALLOWED")
        inputs = [i.name for i in graph.graph.input]
        first = [{"op": n.op_type, "inputs": list(n.input), "outputs": list(n.output)}
                 for n in graph.graph.node if any(i in inputs for i in n.input)][:12]
        image = Image.open(image_path).convert("RGB")
        os.environ["BRAINNET_VISUAL_YOLOX_ONNX"] = str(path)
        os.environ["BRAINNET_VISUAL_YOLOX_SHA256"] = WEIGHT_SHA
        profiles = [run_profile(image, path, profile) for profile in detector.PREPROCESS_PROFILES]
        report = {"schema":"brainnet.r01.yolox_hosted_compatibility.v1",
                  "commit":os.environ.get("GITHUB_SHA"), "weight_sha256":WEIGHT_SHA,
                  "weight_hash_source":"Codex local report, not upstream signed digest",
                  "image_git_blob":IMAGE_BLOB, "image_size":list(image.size),
                  "opencv":cv2.__version__,"numpy":np.__version__,"onnx":onnx.__version__,
                  "download_seconds":download_s,"input_consumers":first,
                  "profiles":profiles,
                  "peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                  "annotated_accuracy_measured":False,"profile_selected":None,
                  "production_promoted":False,"action_authorized":False}
        output = Path(sys.argv[1])
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
