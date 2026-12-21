"""RUID Real-Time WebSocket Robot/Vision Cortex (/ruid/stream) & Step API (/ruid/step)."""
from __future__ import annotations

import base64
import io
import time
from typing import Any

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from PIL import Image
from pydantic import BaseModel, Field

router = APIRouter(prefix="/ruid", tags=["ruid cortex"])

class CortexFrameRequest(BaseModel):
    frame_b64: str | None = None
    command: str = ""
    lang: str = "en"
    mode: str = "shape"
    src_keypoints: list[list[float]] | None = None
    dst_keypoints: list[list[float]] | None = None
    warp_gain: float = Field(default=1.0, ge=0.1, le=3.0)
    prev_centroid: list[float] | None = None

def _decode_b64_image(raw_b64: str) -> Image.Image:
    body = raw_b64.split(",", 1)[1] if "," in raw_b64 else raw_b64
    im = Image.open(io.BytesIO(base64.b64decode(body)))
    im.thumbnail((640, 640))
    return im.convert("RGB")
def process_cortex_step(payload: dict[str, Any]) -> dict[str, Any]:
    from app.core.boards import letter_chain
    from app.core.cell_grid import compute as cell_grid_compute, summary as cell_grid_summary
    from app.core.crawler import crawl_match_text_pixels, crawl_read_image
    from app.core.gpu_pixel_warp import gpu_status, warp_image_array
    from app.core.ruid_formulas import bearing, h5_spatial_lexical_binding, placement_rows, ruid_read
    from app.core.scrape import shape_list

    t0 = time.perf_counter()
    cmd = str(payload.get("command") or "").strip()
    lang = str(payload.get("lang") or "en")
    entry = placement_rows(cmd[:80] or "cortex", lang)
    estart = (entry["row"], entry["col"])

    out: dict[str, Any] = {"ok": True, "entry_cell": entry, "device": gpu_status()["device"]}
    raw_b64 = payload.get("frame_b64")
    if not raw_b64:
        out["ruid"] = ruid_read(label=cmd[:80] or "cortex", text=cmd, language=lang, job="scrape")
        out["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return out

    rgb = _decode_b64_image(raw_b64)
    comp = cell_grid_compute(rgb)
    csum = cell_grid_summary(rgb, precomputed=comp)
    shapes, size, _ = shape_list(rgb)

    primary = shapes[0] if shapes else None
    motion = None
    prev_c = payload.get("prev_centroid")
    if primary and prev_c and len(prev_c) == 2:
        motion = bearing(prev_c, primary["centroid"])

    h5_avg = (sum(h5_spatial_lexical_binding(s["grid_cell"]["row"], s["grid_cell"]["col"], entry["row"], entry["col"])["binding_score"] for s in shapes) / len(shapes)) if shapes else None
    tchain = letter_chain(cmd[:400], lang) if cmd else []
    out.update({
        "shapes_count": len(shapes),
        "primary_target": primary,
        "motion_bearing": motion,
        "f5_grid_entropy": csum["f5_gradient_entropy"],
        "crawl_read": crawl_read_image(comp, start=estart),
        "text_pixel_match": crawl_match_text_pixels(tchain, comp, start=estart) if tchain else None,
        "ruid": ruid_read(label=cmd[:80] or "cortex", text=cmd, language=lang, shapes=shapes, job="shape", grid_f5=csum["f5_gradient_entropy"]["f5_score"], h5_binding_score=h5_avg),
    })

    src_kp, dst_kp = payload.get("src_keypoints"), payload.get("dst_keypoints")
    if src_kp and dst_kp:
        warped = warp_image_array(np.asarray(rgb, dtype=np.uint8), src_kp, dst_kp, gain=float(payload.get("warp_gain", 1.0)))
        buf = io.BytesIO()
        Image.fromarray(warped).save(buf, format="JPEG", quality=82)
        out["warped_frame_b64"] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    out["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out
@router.post("/step")
def cortex_step_http(payload: CortexFrameRequest):
    return process_cortex_step(payload.model_dump())

@router.websocket("/stream")
async def cortex_stream_ws(websocket: WebSocket):
    await websocket.accept()
    prev_centroid = None
    try:
        while True:
            msg = await websocket.receive_json()
            if prev_centroid and "prev_centroid" not in msg:
                msg["prev_centroid"] = prev_centroid
            res = process_cortex_step(msg)
            if res.get("primary_target"):
                prev_centroid = res["primary_target"]["centroid"]
            await websocket.send_json(res)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        await websocket.send_json({"ok": False, "error": str(exc)[:240]})
