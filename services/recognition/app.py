
import logging
import threading
import time

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from findback_common.config import get_settings
from findback_common.perf import disable_power_throttling
from findback_common.vision.detector import FaceDetector
from findback_common.vision.factory import create_embedder

log = logging.getLogger("recognition")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
cfg = get_settings()
disable_power_throttling()   # stay on the fast cores (Windows hybrid CPUs)
cv2.setNumThreads(4)   # leave CPU for the camera worker (default = every core)

app = FastAPI(title="FindBack recognition-service", version="1.0")
detector = FaceDetector(cfg.models_dir / cfg.detector_model, cfg.det_score_threshold, min_face=cfg.min_face_size)
embedder = create_embedder(cfg)
_lock = threading.Lock()  # OpenCV DNN nets are not thread-safe


class FaceOut(BaseModel):
    bbox: list[int]
    det_score: float
    quality: float
    landmarks: list[list[float]]
    embedding: list[float]


class FacesResponse(BaseModel):
    width: int
    height: int
    faces: list[FaceOut]
    latency_ms: float


@app.get("/health")
def health():
    return {"status": "ok", "recognizer": cfg.recognizer, "embedding_dim": cfg.embedding_dim}


@app.post("/v1/faces", response_model=FacesResponse)
def faces(image: UploadFile = File(...)):
    data = image.file.read()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Could not decode image (send JPEG or PNG)")

    with _lock:
        t0 = time.perf_counter()                 # measured inside the lock: compute time, not queueing
        found = detector.detect(img)
        t_det = time.perf_counter()
        found = [embedder.embed(img, f) for f in found]
        ms = (time.perf_counter() - t0) * 1000
    log.debug("detect %.0f ms, embed %d faces %.0f ms", (t_det - t0) * 1000, len(found), ms - (t_det - t0) * 1000)

    return FacesResponse(
        width=img.shape[1], height=img.shape[0], latency_ms=round(ms, 1),
        faces=[FaceOut(bbox=list(f.bbox), det_score=round(f.det_score, 4), quality=f.quality,
                       landmarks=f.landmarks.round(1).tolist(),
                       embedding=f.embedding.round(6).tolist()) for f in found],
    )