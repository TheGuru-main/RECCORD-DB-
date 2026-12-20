"""Server smoke checks: run from GitHub Actions or any machine with the requirements installed.

Run from the repository root: python3 backend/tests/server_smoke.py
Exits non-zero if any check fails.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

results = []


def check(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    results.append(ok)
    print("PASS" if ok else "FAIL", name, "-", detail, flush=True)


img = Image.new("RGB", (400, 150), "white")
dark = Image.new("RGB", (400, 150), "white")
dark.paste((0, 0, 0), (100, 40, 200, 110))


def modes():
    from app.core.scrape import scrape_pil
    out = []
    for m in ("text", "shape", "full"):
        r = scrape_pil(img, "en", "scrape", m)
        out.append(f"{m}={r['timing']['total']}ms")
    return True, " ".join(out)


def ruid_composite():
    from app.core.ruid_formulas import ruid_read
    r = ruid_read(label="Rice", text="Rice 1500", language="en", line_confidences=[0.9], job="receipt")
    ok = 0.0 <= r["composite_score"] <= 1.0
    return ok, str(r["composite_score"])


def position_axis_positive():
    from app.core.grid4d import position_axis
    v = position_axis(1, 0)
    return v > 0, str(round(v, 9))


def full_scrape_ruid():
    from app.core.scrape import scrape_pil
    r = scrape_pil(dark, "en", "scrape", "full")
    ok = 0.0 <= r["ruid"]["composite_score"] <= 1.0 and 0.0 <= r["curvature"]["mean"] <= 1.0
    return ok, f"composite={r['ruid']['composite_score']} curvature={r['curvature']['mean']}"


def cell_summary():
    from app.core.cell_grid import summary
    s = summary(dark)
    ok = s["grid"]["cells"] == 85184 and s["object_bbox"] is not None
    return ok, f"cells={s['grid']['cells']} bbox={s['object_bbox']}"


def cell_window():
    from app.core.cell_grid import window
    w = window(dark, 0, 2, 0, 2)
    return len(w["cells"]) == 4, f"cells={len(w['cells'])}"


def cell_window_limit():
    from app.core.cell_grid import window
    try:
        window(dark, 0, 64, 0, 1331)
        return False, "oversized window was accepted"
    except ValueError:
        return True, "oversized window refused"


check("scrape modes text, shape, full", modes)
check("RUID composite in range", ruid_composite)
check("position axis positive at cell (1, 0)", position_axis_positive)
check("full scrape: RUID composite and curvature in range", full_scrape_ruid)
check("reading grid summary: 85184 cells, object found", cell_summary)
check("reading grid window: 2x2 returns 4 cells", cell_window)
check("reading grid window: oversized request refused", cell_window_limit)

print(f"{sum(results)} of {len(results)} checks passed", flush=True)
sys.exit(0 if all(results) else 1)
