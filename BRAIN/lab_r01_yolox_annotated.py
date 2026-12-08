"""K05c.5: bounded COCO annotated pilot, public hosted CPU only.
Frozen annotation bytes, deterministic selection before inference, no retuning.
Not COCO AP, a negative-image benchmark or an operational detector.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
import time

import cv2
from PIL import Image
import visual_object_detector as detector
from visual_detection_evaluation import evaluate_frame
from lab_r01_yolox_hosted import WEIGHT_URL, WEIGHT_SHA, download

ANN_REV = "da25bae9407d42e18f84872a851d2b483f8924ab"
ANN_URL = "https://huggingface.co/datasets/merve/coco/resolve/" + ANN_REV + "/annotations/instances_val2017.json"
ANN_SHA = "e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f"
PROFILE = "bgr_raw_v1"
SEED = "brainnet-k05c5-r01-fixed-v1"
# COCO official download page documents gs://images.cocodataset.org/val2017.
IMAGE_BASE = "https://storage.googleapis.com/images.cocodataset.org/val2017/"
EXPECTED_MANIFEST_SHA = "c0d82bad66ea77f06cdaf477879c14652d2974c9d94a32ccd44bdcde0020e762"


def choose_manifest(data):
    cats = sorted(data["categories"], key=lambda c: c["id"])
    if tuple(c["name"] for c in cats) != detector.LABELS:
        raise ValueError("COCO_CLASS_MAPPING_MISMATCH")
    mapping = {c["id"]: i for i,c in enumerate(cats)}
    licenses = {c["id"] for c in data["licenses"]
                if c["url"].rstrip("/") == "http://creativecommons.org/licenses/by/2.0"}
    if not licenses:
        raise ValueError("CC_BY_LICENSE_NOT_FOUND")
    by_image = {}
    for a in data["annotations"]:
        by_image.setdefault(a["image_id"], []).append(a)
    strata = {"single": [], "multiple": []}
    for image in data["images"]:
        i, w, h = image["id"], image["width"], image["height"]
        if (image["license"] not in licenses or type(i) is not int
                or not 0 <= i < 10**12 or not 0 < w*h <= 8400000
                or image["file_name"] != f"{i:012d}.jpg"):
            continue
        rows = by_image.get(i, [])
        # No unlabeled images masquerading as certified negatives.
        if not 1 <= len(rows) <= 8:
            continue
        if any(a.get("iscrowd") != 0 or a.get("ignore",0) != 0
               or a["category_id"] not in mapping for a in rows):
            continue
        gt = []
        for a in sorted(rows,key=lambda a:a["id"]):
            x,y,bw,bh = a["bbox"]
            if not (0 <= x < x+bw <= w and 0 <= y < y+bh <= h):
                break
            gt.append({"class_id":mapping[a["category_id"]],
                       "box":[x/w,y/h,(x+bw)/w,(y+bh)/h]})
        if len(gt)!=len(rows) or len({(r["class_id"],tuple(r["box"])) for r in gt})!=len(gt):
            continue
        row = {"id":i,"file_name":image["file_name"],"size":[w,h],
               "license_id":image["license"],"annotations":gt,
               "annotation_ids":[a["id"] for a in sorted(rows,key=lambda a:a["id"])]}
        strata["single" if len(gt)==1 else "multiple"].append(row)
    result = []
    for key in ("single","multiple"):
        ordered = sorted(strata[key],key=lambda r:(hashlib.sha256(
            f"{SEED}:{r['id']}".encode()).hexdigest(),r["id"]))
        if len(ordered)<4:
            raise ValueError("INSUFFICIENT_ELIGIBLE_IMAGES")
        result.extend(dict(r,stratum=key) for r in ordered[:4])
    return result


def summarize(rows):
    scored = [r["evaluation"] for r in rows if r.get("evaluation") is not None]
    tp,fp,fn = (sum(r[k] for r in scored) for k in ("tp","fp","fn"))
    return {"scheduled":len(rows),"scored":len(scored),"failed":len(rows)-len(scored),
            "tp":tp,"fp":fp,"fn":fn,"precision":tp/(tp+fp) if tp+fp else None,
            "recall":tp/(tp+fn) if tp+fn else None,
            "complete":len(scored)==len(rows) and bool(rows)}


def main():
    if os.environ.get("RUNNER_OS")!="Linux" or len(sys.argv)!=2:
        raise SystemExit("Hosted Linux lab only; output path required")
    cv2.setNumThreads(2)
    started=time.perf_counter()
    raw=download(ANN_URL,32*1024*1024)
    if hashlib.sha256(raw).hexdigest()!=ANN_SHA:
        raise ValueError("ANNOTATION_DIGEST_MISMATCH")
    manifest=choose_manifest(json.loads(raw))
    # Commit the sample to the job log before loading the detector or any image.
    frozen=json.dumps(manifest,sort_keys=True,separators=(",",":"),allow_nan=False)
    manifest_sha=hashlib.sha256(frozen.encode()).hexdigest()
    if manifest_sha != EXPECTED_MANIFEST_SHA:
        raise ValueError("FROZEN_MANIFEST_CHANGED")
    print(json.dumps({"manifest_sha256":manifest_sha,"manifest":manifest},allow_nan=False),flush=True)
    weights=download(WEIGHT_URL,16*1024*1024)
    if len(weights)!=3659407 or hashlib.sha256(weights).hexdigest()!=WEIGHT_SHA:
        raise ValueError("WEIGHT_DIGEST_MISMATCH")
    setup_s=time.perf_counter()-started
    rows=[]
    with tempfile.TemporaryDirectory(prefix="k05c5-") as td:
        path=Path(td)/"yolox_nano.onnx"
        path.write_bytes(weights)
        os.environ["BRAINNET_VISUAL_YOLOX_ONNX"]=str(path)
        os.environ["BRAINNET_VISUAL_YOLOX_SHA256"]=WEIGHT_SHA
        for spec in manifest:
            row={"id":spec["id"],"evaluation":None,"detector_receipt":None}
            rows.append(row)
            try:
                url=IMAGE_BASE+spec["file_name"]
                start=time.perf_counter()
                data=download(url,8*1024*1024)
                row["image_download_seconds"]=time.perf_counter()-start
                row["image_sha256"]=hashlib.sha256(data).hexdigest()
                with Image.open(io.BytesIO(data)) as image:
                    if image.format!="JPEG" or list(image.size)!=spec["size"]:
                        raise ValueError("IMAGE_METADATA_MISMATCH")
                    image.load()
                    receipt=detector.detect_configured(image,profile=PROFILE)
                row["detector_receipt"]=receipt
                if receipt.get("preprocessing_profile")!=PROFILE:
                    raise ValueError("PROFILE_NOT_CONFIRMED")
                row["evaluation"]=evaluate_frame(receipt,spec["annotations"],exhaustive=True)
            except Exception as exc:
                row["failure"]=type(exc).__name__+":"+str(exc)[:160]
    report={"schema":"brainnet.k05c5.annotated_pilot.v1","commit":os.environ.get("GITHUB_SHA"),
            "annotation_revision":ANN_REV,"annotation_sha256":ANN_SHA,
            "annotation_source":"COCO val2017 mirror; digest published by mirror, not signed upstream",
            "manifest_sha256":manifest_sha,"manifest":manifest,"selection_seed":SEED,
            "image_source":IMAGE_BASE,
            "weight_sha256":WEIGHT_SHA,"profile":PROFILE,"iou_threshold":.5,
            "setup_seconds":setup_s,"opencv":cv2.__version__,
            "peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
            "rows":rows,"metrics":summarize(rows),
            "annotation_truth_verified":False,"independent_of_detector_training_verified":False,
            "negative_images_evaluated":False,"coco_ap_measured":False,
            "production_promoted":False,"action_authorized":False}
    out=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    Path(sys.argv[1]).write_text(out,encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=="__main__":
    main()
