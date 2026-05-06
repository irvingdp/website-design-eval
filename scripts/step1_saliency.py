"""Step 1 — Q1: 眼睛先看哪裡？

Predicts a saliency map for each page screenshot and measures how much of
the predicted attention falls on the user-specified key elements (CTAs,
hero, primary headings).

Tries DeepGaze IIE first; falls back to OpenCV's StaticSaliencyFineGrained
if DeepGaze isn't available. The fallback is noted in result.json so the
report can warn about reduced fidelity.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Lazy imports below so we can pick the saliency backend at runtime.


async def screenshot_and_boxes(base_url: str, page_path: str, key_selectors: str, out_dir: Path):
    """Take a full-viewport screenshot and capture bounding boxes of key selectors."""
    from playwright.async_api import async_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    page_name = page_path.strip("/").replace("/", "_") or "index"
    shot_path = out_dir / f"{page_name}.screenshot.png"

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 1366, "height": 850})
        page = await ctx.new_page()
        url = base_url.rstrip("/") + page_path
        await page.goto(url, wait_until="networkidle")
        await page.screenshot(path=str(shot_path), full_page=False)

        boxes = []
        for sel in [s.strip() for s in key_selectors.split(",") if s.strip()]:
            try:
                handles = await page.query_selector_all(sel)
            except Exception:
                continue
            for h in handles:
                box = await h.bounding_box()
                if box and box["width"] > 0 and box["height"] > 0:
                    boxes.append({"selector": sel, **box})
        await browser.close()

    return page_name, shot_path, boxes


def predict_saliency(img: np.ndarray):
    """Returns (saliency_map_float01, backend_name)."""
    try:
        import torch
        import deepgaze_pytorch  # type: ignore

        os.environ.setdefault(
            "TORCH_HOME", os.path.expanduser("~/.cache/website-design-eval/torch")
        )
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = deepgaze_pytorch.DeepGazeIIE(pretrained=True).to(device).eval()
        # DeepGaze expects RGB tensor [1,3,H,W] with values 0..255.
        t = torch.from_numpy(img.transpose(2, 0, 1)).float().unsqueeze(0).to(device)
        # Centerbias: uniform fallback (real centerbias is dataset-specific).
        H, W = img.shape[:2]
        centerbias = np.zeros((H, W), dtype=np.float32)
        centerbias_t = torch.from_numpy(centerbias).unsqueeze(0).to(device)
        with torch.no_grad():
            log_density = model(t, centerbias_t)
        density = torch.exp(log_density).squeeze().cpu().numpy()
        density = density / (density.max() + 1e-9)
        return density.astype(np.float32), "DeepGazeIIE"
    except Exception as e:
        print(f"[step1] DeepGaze unavailable ({e}); falling back to OpenCV", file=sys.stderr)
        import cv2

        bgr = img[:, :, ::-1].copy()
        sal = cv2.saliency.StaticSaliencyFineGrained_create()
        ok, m = sal.computeSaliency(bgr)
        if not ok:
            return np.zeros(img.shape[:2], dtype=np.float32), "ZERO"
        m = m.astype(np.float32)
        m /= m.max() + 1e-9
        return m, "OpenCV-StaticSaliencyFineGrained"


def overlay_heatmap(img: np.ndarray, sal: np.ndarray) -> np.ndarray:
    import cv2

    h = (sal * 255).astype(np.uint8)
    h = cv2.applyColorMap(h, cv2.COLORMAP_JET)
    h = h[:, :, ::-1]  # BGR -> RGB
    blended = (0.55 * img + 0.45 * h).astype(np.uint8)
    return blended


def saliency_on_boxes(sal: np.ndarray, boxes):
    H, W = sal.shape
    total = float(sal.sum()) + 1e-9
    mask = np.zeros_like(sal, dtype=bool)
    for b in boxes:
        x0, y0 = max(0, int(b["x"])), max(0, int(b["y"]))
        x1, y1 = min(W, int(b["x"] + b["width"])), min(H, int(b["y"] + b["height"]))
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = True
    inside = float(sal[mask].sum())
    return inside / total, mask


def top_peak_outside_ratio(sal: np.ndarray, mask: np.ndarray, k: int = 3) -> float:
    """Fraction of top-k saliency peaks (sampled on a coarse grid) that fall outside the key-element mask."""
    H, W = sal.shape
    step = max(20, min(H, W) // 40)
    peaks = []
    for y in range(0, H, step):
        for x in range(0, W, step):
            peaks.append((sal[y : y + step, x : x + step].max(), y, x))
    peaks.sort(reverse=True)
    top = peaks[:k]
    outside = sum(1 for _, y, x in top if not mask[y : y + step, x : x + step].any())
    return outside / max(1, len(top))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--pages", nargs="+", required=True)
    ap.add_argument("--key-selectors", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).parent))
    from score import saliency_score  # type: ignore

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    pages_results = []
    backend_used = None
    for page_path in args.pages:
        page_name, shot_path, boxes = await screenshot_and_boxes(
            args.base_url, page_path, args.key_selectors, out_dir
        )
        img = np.array(Image.open(shot_path).convert("RGB"))
        sal, backend = predict_saliency(img)
        backend_used = backend  # last one wins; same backend across pages
        if sal.shape != img.shape[:2]:
            import cv2

            sal = cv2.resize(sal, (img.shape[1], img.shape[0]))
        Image.fromarray((sal * 255).astype(np.uint8)).save(out_dir / f"{page_name}.heatmap.png")
        Image.fromarray(overlay_heatmap(img, sal)).save(out_dir / f"{page_name}.overlay.png")

        ratio_on_key, mask = saliency_on_boxes(sal, boxes)
        outside = top_peak_outside_ratio(sal, mask)
        pages_results.append(
            {
                "page": page_path,
                "saliency_on_key": round(ratio_on_key, 4),
                "top_peak_outside_ratio": round(outside, 4),
                "key_boxes": len(boxes),
            }
        )

    # Aggregate: average across pages
    if pages_results:
        avg_on_key = sum(p["saliency_on_key"] for p in pages_results) / len(pages_results)
        avg_outside = sum(p["top_peak_outside_ratio"] for p in pages_results) / len(pages_results)
    else:
        avg_on_key = avg_outside = 0.0

    score = saliency_score(avg_on_key, avg_outside)
    result = {
        "score": score,
        "saliency_on_key_avg": round(avg_on_key, 4),
        "top_peak_outside_ratio_avg": round(avg_outside, 4),
        "backend": backend_used or "NONE",
        "fallback_used": backend_used != "DeepGazeIIE",
        "pages": pages_results,
    }
    with open(out_dir / "result.json", "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(json.dumps({"step": "Q1", **result}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
