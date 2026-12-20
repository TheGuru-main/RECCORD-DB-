"""One picture through one chosen read. Modes:
  text   OCR lines, tags
  shape  shape geometry, heights and per-shape identifiers
  full   everything: text, shapes, colour fingerprint, humans, four-axis identifier, detections
Used by the scrape endpoint and the batch jobs. Nothing is stored here.
"""
from __future__ import annotations

import time

LOW = 0.6
SHAPE_SIDE = 400
MODES = ("text", "shape", "full")


def shape_list(rgb):
    from app.core.shape_reader import analyse
    from app.core.boards import letter_chain
    from app.core.grid4d import identify
    from app.core.labels import object_label
    small = rgb.convert("L")
    small.thumbnail((SHAPE_SIDE, SHAPE_SIDE))
    w, h = small.size
    px = list(small.getdata())
    dark = sum(px) / len(px) > 127
    flat = [(v < 128) if dark else (v > 127) for v in px]
    mask = [flat[y * w:(y + 1) * w] for y in range(h)]
    out = []
    for sh in analyse(mask):
        ident = identify("shape", letter_chain(sh["class"], "en"), None, [sh], None)
        out.append({
            "class": sh["class"],
            "label": object_label(sh["class"])["label"],
            "bbox": sh["bbox"],
            "centroid": sh["centroid"],
            "area": sh["area"],
            "fill": sh["fill"],
            "aspect": sh["aspect"],
            "corners": sh["corners"],
            "hull_vertices": sh["hull_vertices"],
            "curve_share": sh["curve_share"],
            "straight_ratio": sh["straight_ratio"],
            "solidity": sh["solidity"],
            "identifier": ident,
        })
    return out, [w, h]


def _ocr_lines(rgb, lang):
    import numpy as np
    from app.core.ocr import _engine, _prepare
    found, _ = _engine(lang)(np.array(_prepare(rgb)))
    lines = []
    for item in found or []:
        score = float(item[2]) if len(item) > 2 else 0.0
        lines.append({"text": str(item[1]), "confidence": round(score, 3), "low": score < LOW})
    return lines


def scrape_pil(img, lang: str = "en", job: str = "scrape", mode: str = "full") -> dict:
    from app.core.reader_tags import LABELS, tag_text
    from app.core.boards import letter_chain
    from app.core.grid4d import detections, identify
    from app.core.labels import detect_humans
    from app.core.pixel_grid import fingerprint

    mode = mode if mode in MODES else "full"
    rgb = img.convert("RGB")

    t0 = time.perf_counter()
    lines = _ocr_lines(rgb, lang) if mode in ("text", "full") else []
    text = "\n".join(l["text"] for l in lines)
    tags = tag_text(text) if text else {}
    t1 = time.perf_counter()

    shapes, size = shape_list(rgb) if mode in ("shape", "full") else ([], None)
    t2 = time.perf_counter()

    fp = fingerprint(rgb) if mode == "full" else None
    humans = detect_humans(rgb) if mode == "full" else {"status": "not_run", "reason": "Not part of this scrape", "boxes": []}
    t3 = time.perf_counter()

    ident = None
    if mode == "full":
        name_source = (text.split("\n")[0] if text else "") or "image"
        ident = identify(job, letter_chain(name_source[:80], "en"),
                         letter_chain(text[:4000], "en") if text else None, shapes, fp)
    elif mode == "shape":
        ident = identify("shape", letter_chain("shape", "en"), None, shapes, None)
    elif text:
        ident = identify("test", letter_chain(text.split("\n")[0][:80], "en"), letter_chain(text[:4000], "en"), [], None)

    det = detections(shapes, fp, len(lines))
    return {
        "mode": mode,
        "lang": lang,
        "method": "image scrape",
        "text": text,
        "lines": lines,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "shapes": shapes,
        "image_size": size,
        "humans": humans,
        "identifier": ident,
        "detections": det,
        "timing": {
            "ocr_ms": round((t1 - t0) * 1000, 1),
            "shapes_ms": round((t2 - t1) * 1000, 1),
            "humans_ms": round((t3 - t2) * 1000, 1),
            "total": round((time.perf_counter() - t0) * 1000, 1),
        },
    }


def text_result(text: str, name: str, method: str) -> dict:
    from app.core.reader_tags import LABELS, tag_text
    from app.core.boards import letter_chain
    from app.core.grid4d import detections, identify
    lines = [{"text": l, "confidence": 1.0, "low": False} for l in text.split("\n")]
    tags = tag_text(text)
    ident = identify("test", letter_chain((name or "text")[:80], "en"),
                     letter_chain(text[:4000], "en") if text else None, [], None)
    return {
        "mode": "text",
        "lang": "",
        "method": method,
        "text": text,
        "lines": lines,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "shapes": [],
        "image_size": None,
        "humans": {"status": "not_run", "reason": "No picture in this item", "boxes": []},
        "identifier": ident,
        "detections": detections([], None, len(lines)),
        "timing": {"total": 0.0},
    }
