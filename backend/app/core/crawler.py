"""Grid crawler: one-shot parallel forward walk (K = 85,001) plus backward perturbation (K_BACK = 5, D_BACK = 1).

Forward: K_FORWARD = 85,001 steps from the entry, in row-major order, wrapping over the whole grid.
Backward: from every forward cell, K_BACK = 5 steps of D_BACK = 1 row, wrapping at the top and
bottom edges, with the column held fixed. A cell reached twice counts once.
Includes one-shot vectorized tensor crawl splits and helpers for image reading, text-to-pixel matching,
and image-to-image pixel matching across the 64 x 1331 lattice.
"""
from __future__ import annotations

GRID_ROWS = 64
K_FORWARD = 85001
K_BACK = 5
D_BACK = 1

def crawl_tensor_arrays(start, cols: int, rows: int = GRID_ROWS, k_forward: int = K_FORWARD,
                        k_back: int = K_BACK, d_back: int = D_BACK):
    """One-shot vectorized NumPy computation of all (steps, k_back + 1) crawl cell indices."""
    import numpy as np

    r0, c0 = start
    total = rows * cols
    base = (r0 - 1) * cols + c0
    steps = min(k_forward, total)

    i = np.arange(steps, dtype=np.int64)[:, None]
    flat = (base + i) % total
    fr = (flat // cols) + 1
    fc = flat % cols

    dr = np.arange(k_back + 1, dtype=np.int64)[None, :]
    br = ((fr - dr * d_back - 1) % rows) + 1
    fc_b = np.broadcast_to(fc, br.shape)
    flat_idx = (br - 1) * cols + fc_b
    return br, fc_b, flat_idx

def crawl(start, cols: int, rows: int = GRID_ROWS, k_forward: int = K_FORWARD,
          k_back: int = K_BACK, d_back: int = D_BACK) -> dict:
    r0, c0 = start
    total = rows * cols
    base = (r0 - 1) * cols + c0
    steps = min(k_forward, total)

    try:
        import numpy as np
        br, fc_b, flat_idx = crawl_tensor_arrays(start, cols, rows, k_forward, k_back, d_back)
        flat_1d = flat_idx.ravel()
        _, first_pos = np.unique(flat_1d, return_index=True)
        first_pos.sort()
        br_u = br.ravel()[first_pos].tolist()
        fc_u = fc_b.ravel()[first_pos].tolist()
        cells = list(zip(br_u, fc_u))
    except ImportError:
        seen: set = set()
        cells: list = []
        for i in range(steps):
            flat = (base + i) % total
            fr = flat // cols + 1
            fc = flat % cols
            for dr in range(0, k_back + 1):
                br = (fr - dr * d_back - 1) % rows + 1
                cell = (br, fc)
                if cell not in seen:
                    seen.add(cell)
                    cells.append(cell)

    return {
        "cells": cells,
        "forward_steps": steps,
        "backward_steps": k_back,
        "backward_d": d_back,
        "unique_cells": len(cells),
    }

def crawl_plan(start, cols: int, rows: int = GRID_ROWS) -> dict:
    """Compatibility wrapper: same result as crawl(), with the parameters the lookup reports."""
    out = crawl(start, cols, rows)
    out["params"] = {"forward_k": K_FORWARD, "backward_k": K_BACK, "backward_d": D_BACK}
    out["counts"] = {"forward": out["forward_steps"], "backward": out["unique_cells"] - out["forward_steps"]}
    return out

def crawl_read_image(cell_grid_data: dict, start=(1, 0), cols: int = 1331, rows: int = GRID_ROWS) -> dict:
    """One-shot parallel read of a 64 x 1331 cell_grid tensor along the K=85,001 crawl splits."""
    import numpy as np

    _, _, flat_idx = crawl_tensor_arrays(start, cols, rows, K_FORWARD, K_BACK, D_BACK)
    w_flat = np.asarray(cell_grid_data["weight"], dtype=np.float64).ravel()
    c_flat = np.asarray(cell_grid_data["contrast"], dtype=np.float64).ravel()
    m_flat = np.asarray(cell_grid_data["mask"], dtype=np.float64).ravel()

    split_weights = w_flat[flat_idx].mean(axis=1)
    split_contrasts = c_flat[flat_idx].mean(axis=1)
    split_objects = m_flat[flat_idx].mean(axis=1)

    steps = split_weights.shape[0]
    decay = np.linspace(1.0, 0.0, steps, dtype=np.float64)
    norm = float(decay.sum()) or 1.0

    return {
        "entry": list(start),
        "splits_evaluated": int(flat_idx.size),
        "forward_steps": steps,
        "crawl_weight_mean": round(float(split_weights.mean()), 6),
        "crawl_decay_weight": round(float(np.dot(split_weights, decay) / norm), 6),
        "crawl_contrast_mean": round(float(split_contrasts.mean()), 6),
        "crawl_object_density": round(float(split_objects.mean()), 6),
        "split_profile_8": [round(float(x.mean()), 6) for x in np.array_split(split_weights, 8)],
    }

def crawl_match_text_pixels(text_chain: list[int], cell_grid_data: dict, start=(1, 0),
                            cols: int = 1331, rows: int = GRID_ROWS) -> dict:
    """Match an OCR/query letter chain against the 64 x 1331 image pixel grid via crawl splits."""
    import numpy as np
    from app.core.ruid_formulas import pearson_correlation

    if not text_chain:
        return {"score": 0.0, "correlation": 0.0, "matched_steps": 0}

    _, _, flat_idx = crawl_tensor_arrays(start, cols, rows, K_FORWARD, K_BACK, D_BACK)
    w_flat = np.asarray(cell_grid_data["weight"], dtype=np.float64).ravel()
    m_flat = np.asarray(cell_grid_data["mask"], dtype=np.float64).ravel()

    chain_arr = np.asarray(text_chain, dtype=np.float64)
    sample_steps = np.minimum(chain_arr.astype(np.int64) * 64, flat_idx.shape[0] - 1)
    sampled_cells = flat_idx[sample_steps, 0]

    pixel_weights = w_flat[sampled_cells]
    object_hits = m_flat[sampled_cells]
    norm_chain = (chain_arr % cols) / float(cols)

    corr = pearson_correlation(norm_chain.tolist(), pixel_weights.tolist())
    hit_ratio = float(object_hits.mean()) if object_hits.size else 0.0
    score = max(0.0, min(1.0, 0.5 * ((corr + 1.0) * 0.5) + 0.5 * hit_ratio))
    return {
        "score": round(score, 6),
        "correlation": round(corr, 6),
        "object_hit_ratio": round(hit_ratio, 6),
        "matched_steps": int(sample_steps.size),
    }

def crawl_match_image_pixels(cell_grid_a: dict, cell_grid_b: dict, start=(1, 0),
                             cols: int = 1331, rows: int = GRID_ROWS) -> dict:
    """Compare two images across their K=85,001 crawl splits using correlation and L1 similarity."""
    import numpy as np
    from app.core.ruid_formulas import pearson_correlation

    _, _, flat_idx = crawl_tensor_arrays(start, cols, rows, K_FORWARD, K_BACK, D_BACK)
    wa = np.asarray(cell_grid_a["weight"], dtype=np.float64).ravel()[flat_idx].mean(axis=1)
    wb = np.asarray(cell_grid_b["weight"], dtype=np.float64).ravel()[flat_idx].mean(axis=1)

    stride_a = wa[::332].tolist()
    stride_b = wb[::332].tolist()
    corr = pearson_correlation(stride_a, stride_b)
    l1_sim = float(1.0 - np.mean(np.abs(wa - wb)))
    combined = max(0.0, min(1.0, 0.65 * max(0.0, l1_sim) + 0.35 * ((corr + 1.0) * 0.5)))
    return {
        "score": round(combined, 6),
        "l1_similarity": round(l1_sim, 6),
        "crawl_correlation": round(corr, 6),
        "entry": list(start),
    }
