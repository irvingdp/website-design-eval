#!/usr/bin/env bash
# website-design-eval setup
# Creates a persistent venv at ~/.cache/website-design-eval/venv and installs deps.
# Idempotent: re-running only does work if something is missing.
set -euo pipefail

CACHE="${HOME}/.cache/website-design-eval"
VENV="${CACHE}/venv"
WEIGHTS="${CACHE}/weights"
mkdir -p "${WEIGHTS}"

PY="${PYTHON:-python3.11}"
if ! command -v "${PY}" >/dev/null 2>&1; then
  PY="python3"
fi

if [[ ! -d "${VENV}" ]]; then
  echo "[setup] creating venv at ${VENV}"
  "${PY}" -m venv "${VENV}"
fi

# shellcheck disable=SC1091
source "${VENV}/bin/activate"
python -m pip install --upgrade pip wheel >/dev/null

REQS=(
  "playwright>=1.47"
  "Pillow>=10"
  "numpy>=1.26"
  "opencv-python>=4.10"
  "axe-playwright-python>=0.1.4"
  # Below: deepgaze_pytorch's transitive deps that its setup.py doesn't list.
  # If you remove these, DeepGaze will fail to import and step1 silently falls
  # back to OpenCV — which is harder to diagnose than it sounds, since the
  # script will still produce a result.json. Keep them.
  "einops>=0.7"
  "transformers>=4.40"
  "timm>=1.0"
  "ftfy"
  "regex"
  "tqdm"
)
echo "[setup] installing core deps"
python -m pip install --quiet "${REQS[@]}"

# DeepGaze IIE — try to install, but don't fail the whole setup if it can't.
# torch is heavy; install CPU build for portability.
if ! python -c "import deepgaze_pytorch" 2>/dev/null; then
  echo "[setup] installing torch (CPU) + deepgaze_pytorch — may take a few minutes"
  if ! python -m pip install --quiet "torch>=2.2" --index-url https://download.pytorch.org/whl/cpu; then
    python -m pip install --quiet "torch>=2.2" || {
      echo "[setup] WARN: torch install failed; saliency will use OpenCV fallback"
    }
  fi
  python -m pip install --quiet "deepgaze_pytorch @ git+https://github.com/matthias-k/DeepGaze.git" || {
    echo "[setup] WARN: deepgaze_pytorch install failed; saliency will use OpenCV fallback"
  }
  # OpenAI CLIP — deepgaze_pytorch's CLIP feature extractors need it; not on PyPI.
  python -m pip install --quiet "clip @ git+https://github.com/openai/CLIP.git" || {
    echo "[setup] WARN: openai/CLIP install failed; some DeepGaze backbones unavailable"
  }
fi

echo "[setup] installing Chromium for Playwright"
python -m playwright install chromium >/dev/null

# Pre-warm DeepGaze IIE weights so the first eval run doesn't pay the download cost
if python -c "import deepgaze_pytorch" 2>/dev/null; then
  python - <<'PY' || echo "[setup] WARN: DeepGaze weight prefetch failed; will retry at eval time"
import os, torch
os.environ.setdefault("TORCH_HOME", os.path.expanduser("~/.cache/website-design-eval/torch"))
import deepgaze_pytorch
m = deepgaze_pytorch.DeepGazeIIE(pretrained=True)
print("[setup] DeepGaze IIE weights ready")
PY
fi

echo "[setup] done."
echo "Venv:    ${VENV}"
echo "Weights: ${WEIGHTS}"
echo
echo "Next: run scripts/run_eval.py with the venv's python:"
echo "  ${VENV}/bin/python scripts/run_eval.py --help"
