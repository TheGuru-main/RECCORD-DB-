"""Labels for objects and humans. Pure logic plus an optional person detector.

Object labels come from the fixed shape classes. Human labels come from a person detector only when
its model file is present at backend/models/detect/person.onnx and onnxruntime is installed.
"""
from __future__ import annotations

from pathlib import Path

MODEL = Path(__file__).resolve().parents[2] / "models" / "detect" / "person.onnx"
INPUT = 640
PERSON_CLASS = 0
SCORE_MIN = 0.45
IOU_MAX = 0.5

SHAPE_LABELS = {
    "circle": "Circle", "square": "Square", "rectangle": "Rectangle",
    "triangle": "Triangle", "line": "Line", "shape": "Unclassified shape",
}

def object_label(shape_class: str) -> dict:
    return {"label": SHAPE_LABELS.get(shape_class, "Unclassified shape"), "kind": "shape"}

def _iou(a, b) -> float:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    return inter / union if union > 0 else 0.0

def nms(boxes: list) -> list:
    kept = []
    for box in sorted(boxes, key=lambda b: -b["score"]):
        if all(_iou(box["xyxy"], k["xyxy"]) < IOU_MAX for k in kept):
            kept.append(box)
    return kept

def parse_yolo(rows, width: int, height: int, input_size: int = INPUT) -> list:
    """rows: list of per-prediction lists. Handles [x,y,w,h,obj,c0..] (85 wide) and [x,y,w,h,c0..] (84 wide)."""
    if not rows:
        return []
    cols = len(rows[0])
    out = []
    sx, sy = width / input_size, height / input_size
    for r in rows:
        if cols == 85:
            score = r[4] * r[5 + PERSON_CLASS]
        elif cols == 84:
            score = r[4 + PERSON_CLASS]
        else:
            return []
        if score < SCORE_MIN:
            continue
        x, y, w, h = r[0], r[1], r[2], r[3]
        xyxy = [
            max(0, (x - w / 2) * sx),
            max(0, (y - h / 2) * sy),
            min(width, (x + w / 2) * sx),
            min(height, (y + h / 2) * sy),
        ]
        out.append({
            "label": "Human",
            "kind": "human",
            "score": round(score, 3),
            "xyxy": [round(v, 1) for v in xyxy],
        })
    return nms(out)

_session = None

def person_detector():
    global _session
    if not MODEL.is_file():
        return None
    if _session is None:
        try:
            import onnxruntime as ort
            providers = (
                ["CUDAExecutionProvider", "CPUExecutionProvider"]
                if "CUDAExecutionProvider" in ort.get_available_providers()
                else ["CPUExecutionProvider"]
            )
            _session = ort.InferenceSession(str(MODEL), providers=providers)
        except ImportError:
            return None
    return _session

def detect_humans(img_rgb) -> dict:
    """img_rgb: PIL RGB image. Returns boxes, or a status saying the detector is not installed."""
    sess = person_detector()
    if sess is None:
        return {
            "status": "not_run",
            "reason": "No person detector installed. Add backend/models/detect/person.onnx to run it.",
            "boxes": [],
        }
    import numpy as np
    w, h = img_rgb.size
    resized = img_rgb.resize((INPUT, INPUT))
    x = np.asarray(resized, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    name = sess.get_inputs()[0].name
    out = sess.run(None, {name: x})[0][0]
    if out.shape[0] < out.shape[1]:
        out = out.T
    boxes = parse_yolo(out.tolist(), w, h)
    return {"status": "run", "reason": "", "boxes": boxes}
