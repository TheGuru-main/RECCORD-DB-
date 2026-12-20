"""One picture through one chosen read. Modes:
  text   row-grouped OCR lines, tags, receipt
  shape  shape geometry, heights, per-shape identifiers, pixel curvature
  full   everything: text, shapes, curvature, colour fingerprint, humans, identifier, RUID formulas, detections
Used by the scrape endpoint and the batch jobs. Nothing is stored here.
"""
from __future__ import annotations

import time

SHAPE_SIDE = 400
MODES = ("text", "shape", "full")


def shape_list(rgb):
    from app.core.shape_reader import analyse
    from app.core.boards import letter_chain
    from app.core.curvature import object_mask
    from app.core.grid4d import identify
    from app.core.labels import object_label
    from app.core.ruid_formulas import object_height
    mask, w, h = object_mask(rgb, SHAPE_SIDE)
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
            "height": object_height(sh["bbox"], h),
            "identifier": ident,
        })
    return out, [w, h], mask


def scrape_pil(img, lang: str = "en", job: str = "scrape", mode: str = "full") -> dict:
    from app.core.boards import letter_chain
    from app.core.curvature import pixel_curvature
    from app.core.gsp import normalize_label
    from app.core.grid4d import detections, identify
    from app.core.labels import detect_humans
    from app.core.ocr import ocr_boxes_pil
    from app.core.pixel_pipeline_compat import fingerprint_safe
    from app.core.reader_tags import LABELS, tag_text
    from app.core.ruid_formulas import ruid_read

    try:
        from app.core.reader_tags import parse_receipt_slip
    except ImportError:
        parse_receipt_slip = None

    mode = mode if mode in MODES else "full"
    rgb = img.convert("RGB")

    t0 = time.perf_counter()
    lines = ocr_boxes_pil(rgb, lang=lang) if mode in ("text", "full") else []
    text = "\n".join(l["text"] for l in lines)
    tags = tag_text(text) if text else {}
    receipt = None
    if parse_receipt_slip and text and (job == "receipt" or tags.get("amount")):
        receipt = parse_receipt_slip(text)
    t1 = time.perf_counter()

    shapes, size, mask = shape_list(rgb) if mode in ("shape", "full") else ([], None, None)
    curv = pixel_curvature(mask) if mask else {"mean": 0.0, "boundary_pixels": 0}
    t2 = time.perf_counter()

    fp = fingerprint_safe(rgb) if mode == "full" else None
    humans = detect_humans(rgb) if mode == "full" else {"status": "not_run", "reason": "Not part of this scrape", "boxes": []}
    t3 = time.perf_counter()

    name_source = (text.split("\n")[0] if text else "") or "image"
    label_norm = normalize_label(name_source[:80])
    if mode == "full":
        ident = identify(job, letter_chain(label_norm, "en"),
                         letter_chain(text[:4000], "en") if text else None, shapes, fp)
    elif mode == "shape":
        ident = identify("shape", letter_chain("shape", "en"), None, shapes, None)
    elif text:
        ident = identify("test", letter_chain(label_norm, "en"), letter_chain(text[:4000], "en"), [], None)
    else:
        ident = None

    ruid = ruid_read(label=name_source[:80], text=text[:4000], language=lang, shapes=shapes,
                     fingerprint=fp, line_confidences=[l["confidence"] for l in lines], job=job,
                     curvature=curv["mean"])
    cell_summary = None
    if mode == "full":
        from app.core.cell_grid import summary as cell_grid_summary
        cell_summary = cell_grid_summary(rgb)
    det = detections(shapes, fp, len(lines))
    return {
        "mode": mode,
        "scraper": "RUID",
        "lang": lang,
        "method": "image scrape",
        "text": text,
        "lines": lines,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "receipt": receipt,
        "shapes": shapes,
        "curvature": curv,
        "image_size": size,
        "humans": humans,
        "identifier": ident,
        "ruid": ruid,
        "detections": det,
        "cell_summary": cell_summary,
        "timing": {
            "ocr_ms": round((t1 - t0) * 1000, 1),
            "shapes_ms": round((t2 - t1) * 1000, 1),
            "humans_ms": round((t3 - t2) * 1000, 1),
            "total": round((time.perf_counter() - t0) * 1000, 1),
        },
    }


def text_result(text: str, name: str, method: str) -> dict:
    from app.core.boards import letter_chain
    from app.core.grid4d import detections, identify
    from app.core.gsp import normalize_label
    from app.core.reader_tags import LABELS, tag_text
    from app.core.ruid_formulas import ruid_read
    lines = [{"text": l, "confidence": 1.0, "low": False} for l in text.split("\n")]
    tags = tag_text(text)
    label_norm = normalize_label((name or "text")[:80])
    ident = identify("test", letter_chain(label_norm, "en"),
                     letter_chain(text[:4000], "en") if text else None, [], None)
    ruid = ruid_read(label=(name or "text")[:80], text=text[:4000], language="en", job="scrape")
    return {
        "mode": "text",
        "scraper": "RUID",
        "lang": "",
        "method": method,
        "text": text,
        "lines": lines,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "receipt": None,
        "shapes": [],
        "curvature": {"mean": 0.0, "boundary_pixels": 0},
        "image_size": None,
        "humans": {"status": "not_run", "reason": "No picture in this item", "boxes": []},
        "identifier": ident,
        "ruid": ruid,
        "detections": detections([], None, len(lines)),
        "timing": {"total": 0.0},
    }
