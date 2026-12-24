"""Offline CPU inference adapter. Only accepts an already authorized crop."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT = Path(os.getenv('BRAINNET_GUI_HOME', r'D:\Modelos\GUI-V8'))
PYTHON = ROOT/'venv/Scripts/python.exe'
WEIGHTS = ROOT/'OmniParser/icon_detect/model.pt'
SHA = 'dab3d4351ad00b035db829909a4db98354d5a90f6990e4ac00222a9a95d4bf57'
OCR = ('PP-OCRv5_mobile_det','latin_PP-OCRv5_mobile_rec')
LOCK = threading.Lock()


def inventory():
    return {'python':PYTHON.is_file(), 'OmniParser':WEIGHTS.is_file(),
            'v3':(ROOT/'OmniParser/icon_detect_v3/model.pt').is_file(),
            'caption':(ROOT/'OmniParser/icon_caption/model.safetensors').is_file(),
            'PaddleOCR':all((ROOT/'OCR'/s/'inference.pdiparams').is_file() for s in OCR),
            'Atlas4B':all((ROOT/'OS-Atlas'/f'model-{i:05d}-of-00002.safetensors').is_file() for i in (1,2))}


def analyze(frame, mode, check, timeout=65):
    if mode not in ('icons','ocr') or not PYTHON.is_file():
        return {'status':'UNAVAILABLE'}
    import psutil
    if psutil.virtual_memory().available < 2200*1024**2:
        return {'status':'LOW_MEMORY'}
    if not LOCK.acquire(False):
        return {'status':'BUSY'}
    try:
        check()
        image=frame.convert('RGB')
        image.thumbnail((1280,720) if mode=='ocr' else (1920,1080))
        buf=io.BytesIO()
        image.save(buf,format='PNG')
        env=dict(os.environ, HF_HUB_OFFLINE='1',YOLO_OFFLINE='true',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',
                 YOLO_CONFIG_DIR=str(ROOT/'settings'),OMP_NUM_THREADS='1',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        with subprocess.Popen([str(PYTHON),'-I','-B',str(Path(__file__).resolve()),mode],
                              cwd=ROOT, stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            deadline=time.monotonic()+timeout
            payload=buf.getvalue()
            try:
                while time.monotonic()<deadline:
                    check()
                    try:
                        out,_=proc.communicate(payload,timeout=.25)
                        check()
                        break
                    except subprocess.TimeoutExpired:
                        payload=None
                else:
                    return {'status':'TIMEOUT'}
            finally:
                if proc.poll() is None:
                    proc.kill()
        if proc.returncode or b'BN_RESULT=' not in out:
            return {'status':'WORKER_ERROR'}
        return json.loads(out.rsplit(b'BN_RESULT=',1)[1].splitlines()[0])
    finally:
        LOCK.release()


def infer(image,mode):
    import numpy as np
    if mode=='icons':
        with WEIGHTS.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:
                return {'status':'HASH_MISMATCH'}
        import torch
        torch.set_num_threads(2)
        from ultralytics import YOLO
        model=YOLO(str(WEIGHTS), task='detect')
        boxes=model.predict(image,device='cpu',imgsz=640,conf=.25,max_det=100,verbose=False)[0].boxes
        return {'status':'OK','boxes':boxes.xyxyn.tolist()}
    from paddleocr import PaddleOCR
    model=PaddleOCR(text_detection_model_dir=str(ROOT/'OCR'/OCR[0]),text_detection_model_name=OCR[0],
                    text_recognition_model_dir=str(ROOT/'OCR'/OCR[1]),text_recognition_model_name=OCR[1],
                    use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=False,
                    device='cpu',cpu_threads=2,enable_mkldnn=False)
    result=next(iter(model.predict(np.array(image)[:,:,::-1].copy())))
    return {'status':'OK','words':[s[:100] for s,c in zip(result['rec_texts'],result['rec_scores']) if c>=.7][:50]}


if __name__=='__main__':
    raw=sys.stdin.buffer.read(9000000)
    from PIL import Image
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.width>1920 or im.height>1080 or im.format!='PNG':
                raise ValueError('bounds')
            result=infer(im.convert('RGB'),sys.argv[1])
    except Exception as exc:
        result={'status':type(exc).__name__}
    print('BN_RESULT='+json.dumps(result))
