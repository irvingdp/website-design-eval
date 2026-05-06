# website-design-eval

A Claude Code skill that evaluates website design across **2 dimensions / 4 quantifiable questions**, produces a fix plan, applies fixes, and re-runs until the design passes — or honestly explains what didn't.

## What it measures

| Dimension | Question | Tool |
|---|---|---|
| 視覺感知 (Perception) | **Q1.** 眼睛先看哪裡？ | DeepGaze IIE saliency (OpenCV fallback) |
| 視覺感知 (Perception) | **Q4.** 整體看起來一致嗎？ | Playwright `getComputedStyle` aggregation |
| 認知與行動 (Cognition & Action) | **Q2.** 看到了，看得懂嗎？ | axe-core (WCAG) + 中文 sentence/contrast |
| 認知與行動 (Cognition & Action) | **Q3.** 採取行動了嗎？ *(opt-in)* | Playwright driven by a Claude Code subagent |

Pass criteria: every measured score ≥ 80. Iteration budget: 3 rounds by default.

By default the skill runs Q1+Q2+Q4 (the cheap, automated dimensions). **Q3 is opt-in** — it dispatches a subagent that drives the browser like a real first-time user, which takes a few minutes and burns subagent tokens. Trigger Q3 with phrasing like "test if a user can actually finish the booking flow" or "run the agent simulation".

## Installation

This skill is meant to live at `~/.claude/skills/website-design-eval/`. Clone there, then run setup:

```sh
git clone https://github.com/irvingdp/website-design-eval.git ~/.claude/skills/website-design-eval
bash ~/.claude/skills/website-design-eval/scripts/setup.sh
```

`setup.sh` creates an isolated venv at `~/.cache/website-design-eval/venv` (kept across runs) and installs:
- `playwright` + Chromium
- `torch` (CPU build) + `deepgaze_pytorch` + the OpenAI CLIP package + `einops`/`transformers`/`timm` (transitive deps that `deepgaze_pytorch` doesn't list)
- `opencv-python`, `axe-playwright-python`, `Pillow`, `numpy`

First run takes 3–5 min (downloads ~1.5 GB of torch + Chromium + DeepGaze weights). Subsequent invocations are fast — weights and chromium are cached.

`setup.sh` is idempotent; re-run it any time without harm. If `deepgaze_pytorch` fails to install, Q1 falls back to OpenCV's `StaticSaliencyFineGrained` and the report flags the degradation explicitly.

## Usage

In Claude Code, the skill triggers on phrases like:

- "evaluate the design of …" / "audit the UX of …"
- "is this landing page any good?" / "score my website"
- "fix the design issues on …" / "make the design better"

Claude reads `SKILL.md`, asks for the target site (a local directory or a URL), and runs the pipeline. Outputs land in `<project>/.design-eval/iter-N/` with per-step JSON, screenshots, heatmaps, and a `report.md` rolling them up.

If the loop runs more than one iteration, every iteration is committed (`design-eval: iter-N fixes`) so any regression can be reverted by checking out the prior commit.

## Layout

```
website-design-eval/
├── SKILL.md                              ← Claude reads this on trigger
├── scripts/
│   ├── setup.sh                          ← venv + chromium + DeepGaze weights
│   ├── run_eval.py                       ← orchestrator (Q1+Q2+Q4 in parallel)
│   ├── step1_saliency.py                 ← DeepGaze IIE + key-element overlap
│   ├── step2_readability.py              ← axe-core + 中文 sentence/contrast
│   ├── step4_consistency.py              ← getComputedStyle aggregation
│   └── score.py                          ← all 4 score formulas (single source)
├── references/
│   ├── scoring.md                        ← derivations + what 80 means
│   ├── setup.md                          ← manual install if setup.sh fails
│   ├── fix-loop.md                       ← how to write good fix plans
│   └── step3-subagent.md                 ← Q3 brief template + constraints
├── assets/
│   └── final-report-template.md          ← scaffold for the wrap-up report
└── evals/
    └── evals.json                        ← test prompts
```

## Why these tools, why this scoring

`references/scoring.md` walks through each formula. Short version: thresholds came from running the pipeline on small reference sites (high-quality marketing pages and intentionally degraded versions of them). 80 means "passes a basic professional eye-test", not "follows an academic standard". When the score and your gut disagree, the artefacts (heatmaps, axe violations, agent trajectory) are the source of truth — the score exists to focus attention, not replace judgement.

`references/fix-loop.md` covers the discipline of writing good fix-plans (cite numbers, name files, predict score deltas, 3–6 changes per round, never bundle).

## Requirements

- macOS or Linux
- Python 3.11 (3.12 also works; 3.13 was unreliable last we checked due to axe-playwright wheels)
- ~2 GB free disk for the venv + weights + Chromium
- For Q3 only: a Claude Code session (the subagent is dispatched from the calling session — no separate API key needed)

## License

MIT — see `LICENSE`.
