"""GPU-accelerated continuous pixel-grid warping for live face/body motion transfer.

Recalculates a dense 2D sampling grid (H x W x 2) from sparse driving keypoints (face mesh or body pose)
using Thin-Plate Spline (TPS) / RBF displacement interpolation and backward bilinear resampling.
Uses PyTorch CUDA on custom GPU servers and falls back to vectorized NumPy on CPU/Termux.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

try:
    import torch
    import torch.nn.functional as F
    _HAS_TORCH = True
except ImportError:
    torch = None
    F = None
    _HAS_TORCH = False


def gpu_status() -> dict[str, Any]:
    cuda_ok = bool(_HAS_TORCH and torch.cuda.is_available())
    device_name = torch.cuda.get_device_name(0) if cuda_ok else "cpu"
    vram_mb = round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 1) if cuda_ok else 0.0
    ort_providers = []
    try:
        import onnxruntime as ort
        ort_providers = ort.get_available_providers()
    except Exception:
        pass
    return {
        "torch_installed": _HAS_TORCH,
        "cuda_available": cuda_ok,
        "device": device_name,
        "vram_mb": vram_mb,
        "onnx_providers": ort_providers,
    }


def _tps_kernel(r2: np.ndarray) -> np.ndarray:
    return r2 * np.log(r2 + 1e-8) * 0.5


def solve_tps_weights(src_pts: np.ndarray, dst_pts: np.ndarray, reg: float = 1e-3) -> tuple[np.ndarray, np.ndarray]:
    """Solve Thin-Plate Spline weights (W, A) mapping target grid points -> source image coordinates."""
    n = src_pts.shape[0]
    diff = dst_pts[:, None, :] - dst_pts[None, :, :]
    r2 = np.sum(diff ** 2, axis=-1)
    K = _tps_kernel(r2) + np.eye(n, dtype=np.float32) * reg
    P = np.concatenate([np.ones((n, 1), dtype=np.float32), dst_pts], axis=1)

    top = np.concatenate([K, P], axis=1)
    bot = np.concatenate([P.T, np.zeros((3, 3), dtype=np.float32)], axis=1)
    L = np.concatenate([top, bot], axis=0)

    Y = np.concatenate([src_pts, np.zeros((3, 2), dtype=np.float32)], axis=0)
    params = np.linalg.solve(L, Y)
    return params[:n], params[n:]


def build_sampling_grid(
    height: int,
    width: int,
    src_keypoints: list[list[float]],
    dst_keypoints: list[list[float]],
    gain: float = 1.0,
) -> np.ndarray:
    """Compute normalized [-1, 1] sampling grid (H, W, 2) from normalized [0, 1] keypoints."""
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    base_grid = np.stack([gx, gy], axis=-1)

    if not src_keypoints or not dst_keypoints or len(src_keypoints) != len(dst_keypoints):
        return base_grid * 2.0 - 1.0

    src = np.asarray(src_keypoints, dtype=np.float32)
    dst = src + gain * (np.asarray(dst_keypoints, dtype=np.float32) - src)

    W, A = solve_tps_weights(src, dst)
    flat_pts = base_grid.reshape(-1, 2)
    diff = flat_pts[:, None, :] - dst[None, :, :]
    r2 = np.sum(diff ** 2, axis=-1)
    U = _tps_kernel(r2)

    P_grid = np.concatenate([np.ones((flat_pts.shape[0], 1), dtype=np.float32), flat_pts], axis=1)
    mapped = U @ W + P_grid @ A
    norm_grid = np.clip(mapped.reshape(height, width, 2) * 2.0 - 1.0, -1.0, 1.0)
    return norm_grid


def warp_image_array(
    img_rgb: np.ndarray,
    src_keypoints: list[list[float]],
    dst_keypoints: list[list[float]],
    gain: float = 1.0,
) -> np.ndarray:
    """Warp an HxWx3 uint8 RGB image on GPU (PyTorch CUDA grid_sample) or CPU fallback."""
    h, w, _ = img_rgb.shape
    grid_norm = build_sampling_grid(h, w, src_keypoints, dst_keypoints, gain=gain)

    if _HAS_TORCH:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        with torch.no_grad():
            src_t = torch.from_numpy(img_rgb).to(device=device, dtype=torch.float32).permute(2, 0, 1).unsqueeze(0)
            grid_t = torch.from_numpy(grid_norm).to(device=device, dtype=torch.float32).unsqueeze(0)
            warped_t = F.grid_sample(src_t, grid_t, mode="bilinear", padding_mode="border", align_corners=True)
            out = warped_t.squeeze(0).permute(1, 2, 0).clamp(0, 255).byte().cpu().numpy()
            return out

    # Pure NumPy bilinear interpolation fallback
    u = (grid_norm[..., 0] + 1.0) * 0.5 * (w - 1)
    v = (grid_norm[..., 1] + 1.0) * 0.5 * (h - 1)
    u0 = np.clip(np.floor(u).astype(np.int32), 0, w - 1)
    v0 = np.clip(np.floor(v).astype(np.int32), 0, h - 1)
    u1 = np.clip(u0 + 1, 0, w - 1)
    v1 = np.clip(v0 + 1, 0, h - 1)

    alpha = (u - u0)[..., None]
    beta = (v - v0)[..., None]

    Ia = img_rgb[v0, u0].astype(np.float32)
    Ib = img_rgb[v0, u1].astype(np.float32)
    Ic = img_rgb[v1, u0].astype(np.float32)
    Id = img_rgb[v1, u1].astype(np.float32)

    out = (1 - alpha) * (1 - beta) * Ia + alpha * (1 - beta) * Ib + (1 - alpha) * beta * Ic + alpha * beta * Id
    return np.clip(out, 0, 255).astype(np.uint8)
