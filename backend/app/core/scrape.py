"""One picture through the full read, as one function. Used by the scrape endpoint, jobs and zips.

Returns text, lines, tags, shapes (with geometry), humans, colour fingerprint, the four-axis identifier,
detections and per-stage timing in milliseconds. Nothing is stored here.
"""

from __future__ import annotations

import time

LOW = 0.6
SHAPE_SIDE = 400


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


def scrape_pil(img, lang: str = "en", job: str = "scrape") -> dict:
    import numpy as np
    from app.core.ocr import _engine, _prepare
    from app.core.reader_tags import tag_text, LABELS
    from app.core.boards import letter_chain
    from app.core.grid4d import identify, detections
    from app.core.pixel_grid import fingerprint
    from app.core.labels import detect_humans

    t0 = time.perf_counter()
    rgb = img.convert("RGB")
    prepared = _prepare(rgb)
    t1 = time.perf_counter()
    found, _ = _engine(lang)(np.array(prepared))
    t2 = time.perf_counter()
    lines = []
    for item in found or []:
        score = float(item[2]) if len(item) > 2 else 0.0
        lines.append({"text": str(item[1]), "confidence": round(score, 3), "low": score < LOW})
    text = "\n".join(l["text"] for l in lines)
    tags = tag_text(text)
    shapes, size = shape_list(rgb)
    t3 = time.perf_counter()
    fp = fingerprint(rgb)
    humans = detect_humans(rgb)
    t4 = time.perf_counter()
    name_source = (text.split("\n")[0] if text else "") or "image"
    ident = identify(job, letter_chain(name_source[:80], "en"),
                     letter_chain(text[:4000], "en") if text else None, shapes, fp)
    det = detections(shapes, fp, len(lines))
    return {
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
            "prepare_ms": round((t1 - t0) * 1000, 1),
            "ocr_ms": round((t2 - t1) * 1000, 1),
            "shapes_ms": round((t3 - t2) * 1000, 1),
            "humans_ms": round((t4 - t3) * 1000, 1),
            "total": round((t4 - t0) * 1000, 1),
        },
    }


def text_result(text: str, name: str, method: str) -> dict:
    from app.core.reader_tags import tag_text, LABELS
    from app.core.boards import letter_chain
    from app.core.grid4d import identify, detections
    lines = [{"text": l, "confidence": 1.0, "low": False} for l in text.split("\n")]
    tags = tag_text(text)
    ident = identify("test", letter_chain((name or "text")[:80], "en"),
                     letter_chain(text[:4000], "en") if text else None, [], None)
    return {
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
