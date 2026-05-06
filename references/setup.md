# Manual setup notes

`scripts/setup.sh` should handle everything. If it doesn't, here's the manual recipe.

## Layout

Everything lives under `~/.cache/website-design-eval/`:
- `venv/` — the Python 3.11 venv
- `weights/` — DeepGaze IIE weights (downloaded at first use)
- `torch/` — PyTorch hub cache (centerbias, etc.)

This is intentionally separate from any per-project venv: the deps are big
(torch + chromium ~1.5 GB) and you want them shared across projects.

## Pieces

### Python

3.11 is the sweet spot — torch wheels are reliable here and `playwright`
plays nicely with async. 3.12 also works; 3.13 was unreliable last we checked
because some pinned axe-playwright versions hadn't published wheels.

### torch + DeepGaze IIE

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install "deepgaze_pytorch @ git+https://github.com/matthias-k/DeepGaze.git"
```

If torch installation fails (out of disk, weird platform): the saliency step
will automatically use OpenCV's `StaticSaliencyFineGrained` instead, and the
report will note that the Q1 number is degraded. Don't try to mask this —
real eye-gaze prediction is meaningfully better than static saliency, and a
user reading the report deserves to know.

### Playwright

```sh
pip install playwright
python -m playwright install chromium
```

### axe-core

`axe-playwright-python` ships axe.js with the package — no separate install.

### Q3 (subagent — no API key needed)

Step 3 is dispatched as a Claude Code subagent rather than as a script —
it re-uses the calling session's auth, so there's nothing to install or
export here. See `step3-subagent.md` for the brief template and how to wire
the subagent's outputs into the orchestrator's `iter-N/step3-agent/`
directory.

## Smoke test

After setup, run:

```sh
~/.cache/website-design-eval/venv/bin/python -c "import torch, deepgaze_pytorch, playwright, cv2, axe_playwright_python; print('ok')"
```

If that prints `ok`, you're good.
