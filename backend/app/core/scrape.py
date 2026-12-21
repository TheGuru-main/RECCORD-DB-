"""One picture through deterministic 64 x 1331 multi-stream reads."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import time

SHAPE_SIDE = 400
MODES = ("text", "shape", "full")
_STREAM_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="ruid-stream")

def _to_64x1331(cx: float, cy: float, src_w: int, src_h: int) -> dict:
    from app.core.cell_grid import COLS, ROWS
    from app.core.ruid_formulas import cell_index_0, h1_linear_position
    sw, sh = max(1, int(src_w)), max(1, int(src_h))
    scale = min(COLS / sw, ROWS / sh)
    nw, nh = max(1, min(COLS, round(sw * scale))), max(1, min(ROWS, round(sh * scale)))
    ox, oy = (COLS - nw) // 2, (ROWS - nh) // 2
    col = min(COLS - 1, max(0, int(ox + (cx / sw) * nw)))
    row_1 = min(ROWS - 1, max(0, int(oy + (cy / sh) * nh))) + 1
    return {"row": row_1, "col": col, "cell_index": cell_index_0(row_1, col), "linear_position": h1_linear_position(row_1, col)}

def shape_list(rgb):
    from app.core.shape_reader import analyse
    from app.core.boards import letter_chain
    from app.core.curvature import object_mask
    from app.core.grid4d import identify
    from app.core.labels import object_label
    from app.core.ruid_formulas import h5_spatial_lexical_binding, object_height, placement_rows
    mask, w, h = object_mask(rgb, SHAPE_SIDE)
    out = []
    for sh in analyse(mask):
        ident = identify("shape", letter_chain(sh["class"], "en"), None, [sh], None)
        gpos = _to_64x1331(sh["centroid"][0], sh["centroid"][1], w, h)
        lex = placement_rows(sh["class"], "en")
        h5 = h5_spatial_lexical_binding(gpos["row"], gpos["col"], lex["row"], lex["col"])
        out.append({"class": sh["class"], "label": object_label(sh["class"])["label"], "bbox": sh["bbox"], "centroid": sh["centroid"], "grid_cell": gpos, "h5_binding": h5, "area": sh["area"], "fill": sh["fill"], "aspect": sh["aspect"], "corners": sh["corners"], "hull_vertices": sh["hull_vertices"], "curve_share": sh["curve_share"], "straight_ratio": sh["straight_ratio"], "solidity": sh["solidity"], "height": object_height(sh["bbox"], h), "identifier": ident})
    return out, [w, h], mask
def _stream_ocr(rgb, lang: str, job: str):
    from app.core.ocr import ocr_boxes_pil
    from app.core.reader_tags import tag_text
    from app.core.ruid_formulas import binomial_cdf, h5_spatial_lexical_binding, placement_rows
    try:
        from app.core.reader_tags import parse_receipt_slip
    except ImportError:
        parse_receipt_slip = None
    t0, (w, h) = time.perf_counter(), rgb.size
    lines = ocr_boxes_pil(rgb, lang=lang)
    for ln in lines:
        b, entry = ln.get("bbox"), placement_rows(ln["text"][:80], lang)
        ln["entry_cell"] = {"row": entry["row"], "col": entry["col"], "chain_row": entry["chain_row"]}
        if b and len(b) == 4:
            gc = _to_64x1331(0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3]), w, h)
            ln["grid_cell"], ln["h5_binding"] = gc, h5_spatial_lexical_binding(gc["row"], gc["col"], entry["row"], entry["col"])
    text = "\n".join(l["text"] for l in lines)
    tags = tag_text(text) if text else {}
    receipt = parse_receipt_slip(text) if (parse_receipt_slip and text and (job == "receipt" or tags.get("amount"))) else None
    cdf = binomial_cdf(len(lines), sum(1 for l in lines if not l.get("low")), 0.85) if lines else 1.0
    return lines, text, tags, receipt, cdf, round((time.perf_counter() - t0) * 1000, 1)

def _stream_shapes(rgb):
    from app.core.curvature import pixel_curvature
    t0 = time.perf_counter()
    shapes, size, mask = shape_list(rgb)
    curv = pixel_curvature(mask) if mask else {"mean": 0.0, "boundary_pixels": 0}
    return shapes, size, curv, round((time.perf_counter() - t0) * 1000, 1)

def _stream_visual_grid(rgb, run_heavy: bool = True):
    from app.core.cell_grid import compute as cell_grid_compute, summary as cell_grid_summary
    from app.core.labels import detect_humans
    from app.core.pixel_pipeline_compat import fingerprint_safe
    t0 = time.perf_counter()
    comp = cell_grid_compute(rgb)
    csum = cell_grid_summary(rgb, precomputed=comp)
    fp = fingerprint_safe(rgb) if run_heavy else None
    hum = detect_humans(rgb) if run_heavy else {"status": "not_run", "reason": "Not part of this scrape", "boxes": []}
    return fp, hum, csum, comp, round((time.perf_counter() - t0) * 1000, 1)

def scrape_pil(img, lang: str = "en", job: str = "scrape", mode: str = "full") -> dict:
    from app.core.boards import letter_chain
    from app.core.crawler import crawl_match_text_pixels, crawl_read_image
    from app.core.gsp import normalize_label
    from app.core.grid4d import detections, identify
    from app.core.reader_tags import LABELS
    from app.core.ruid_formulas import h5_spatial_lexical_binding, placement_rows, ruid_read
    mode, rgb, t0 = (mode if mode in MODES else "full"), img.convert("RGB"), time.perf_counter()
    f_ocr = _STREAM_POOL.submit(_stream_ocr, rgb, lang, job) if mode in ("text", "full") else None
    f_shp = _STREAM_POOL.submit(_stream_shapes, rgb) if mode in ("shape", "full") else None
    f_vis = _STREAM_POOL.submit(_stream_visual_grid, rgb, mode == "full")
    lines, text, tags, receipt, cdf, ocr_ms = f_ocr.result() if f_ocr else ([], "", {}, None, 1.0, 0.0)
    shapes, size, curv, shp_ms = f_shp.result() if f_shp else ([], None, {"mean": 0.0, "boundary_pixels": 0}, 0.0)
    fp, hum, csum, comp, vis_ms = f_vis.result()
    nsrc = (text.split("\n")[0] if text else "") or "image"
    lnorm, tchain = normalize_label(nsrc[:80]), (letter_chain(text[:4000], lang) if text else [])
    eplace = placement_rows(nsrc[:80], lang)
    estart = (eplace["row"], eplace["col"])
    cread = crawl_read_image(comp, start=estart)
    tpm = crawl_match_text_pixels(tchain, comp, start=estart) if tchain else None
    h5_avg = (sum(h5_spatial_lexical_binding(s["grid_cell"]["row"], s["grid_cell"]["col"], eplace["row"], eplace["col"])["binding_score"] for s in shapes) / len(shapes)) if shapes else None
    ident = identify(job, letter_chain(lnorm, "en"), letter_chain(text[:4000], "en") if text else None, shapes, fp) if mode == "full" else (identify("shape", letter_chain("shape", "en"), None, shapes, None) if mode == "shape" else (identify("test", letter_chain(lnorm, "en"), letter_chain(text[:4000], "en"), [], None) if text else None))
    ruid = ruid_read(label=nsrc[:80], text=text[:4000], language=lang, shapes=shapes, fingerprint=fp, line_confidences=[l["confidence"] for l in lines], job=job, curvature=curv["mean"], grid_f5=(csum or {}).get("f5_gradient_entropy", {}).get("f5_score", 0.0), h5_binding_score=h5_avg)
    return {"mode": mode, "scraper": "RUID", "lang": lang, "method": "image scrape", "text": text, "lines": lines, "line_quality_cdf": cdf, "tags": tags, "labels": {k: LABELS.get(k, k) for k in tags}, "receipt": receipt, "shapes": shapes, "curvature": curv, "image_size": size, "humans": hum, "identifier": ident, "ruid": ruid, "detections": detections(shapes, fp, len(lines)), "cell_summary": csum, "crawl_read": cread, "text_pixel_match": tpm, "timing": {"ocr_ms": ocr_ms, "shapes_ms": shp_ms, "humans_ms": vis_ms, "total": round((time.perf_counter() - t0) * 1000, 1)}}
def text_result(text: str, name: str, method: str) -> dict:
    from app.core.boards import letter_chain
    from app.core.grid4d import detections, identify
    from app.core.gsp import normalize_label
    from app.core.reader_tags import LABELS, tag_text
    from app.core.ruid_formulas import placement_rows, ruid_read
    lines = [{"text": ln, "confidence": 1.0, "low": False, "entry_cell": {"row": (e := placement_rows((ln or "line")[:80], "en"))["row"], "col": e["col"], "chain_row": e["chain_row"]}} for ln in text.split("\n")]
    tags = tag_text(text)
    lnorm = normalize_label((name or "text")[:80])
    ident = identify("test", letter_chain(lnorm, "en"), letter_chain(text[:4000], "en") if text else None, [], None)
    ruid = ruid_read(label=(name or "text")[:80], text=text[:4000], language="en", job="scrape")
    return {"mode": "text", "scraper": "RUID", "lang": "", "method": method, "text": text, "lines": lines, "tags": tags, "labels": {k: LABELS.get(k, k) for k in tags}, "receipt": None, "shapes": [], "curvature": {"mean": 0.0, "boundary_pixels": 0}, "image_size": None, "humans": {"status": "not_run", "reason": "No picture in this item", "boxes": []}, "identifier": ident, "ruid": ruid, "detections": detections([], None, len(lines)), "timing": {"total": 0.0}}
