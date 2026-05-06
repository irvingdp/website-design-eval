---
name: website-design-eval
description: Use when the user wants to evaluate, audit, score, or systematically improve the design of a website (landing page, marketing site, dashboard, web app). This skill runs a 4-step quantitative pipeline (eye-gaze prediction with DeepGaze IIE, readability + WCAG accessibility, AI-agent task simulation, CSS consistency via Playwright), produces a fix plan, applies fixes, and re-runs until pass criteria are met. Trigger this whenever the user asks to "evaluate the design", "audit the UX", "check if my landing page is good", "score my website", "is this design any good", "fix the design issues", or anything similar — even if they don't mention all four tools by name. Also trigger on requests like "make the design better", "improve the homepage", "is the visual hierarchy working", or "test if a user could actually book through this flow". This is a closed-loop evaluator: it does not just produce a report, it iterates until the design passes.
---

# Website Design Evaluator (Closed-Loop)

Evaluate a website on **2 dimensions / 4 quantifiable questions**, produce a fix plan, apply the fixes, and re-run the evaluation until each question scores ≥ 80 or the iteration budget is exhausted.

## The 2 dimensions, 4 questions

| Dimension | Question | Tool | Scored 0–100 |
|---|---|---|---|
| **A. 視覺感知 (Perception)** | Q1. 眼睛先看哪裡？注意力是否落在重點元素上？ | DeepGaze IIE (saliency prediction) | `saliency_score` |
| **A. 視覺感知 (Perception)** | Q4. 整體看起來一致嗎？視覺語言是否統一？ | Playwright `getComputedStyle` aggregation | `consistency_score` |
| **B. 認知與行動 (Cognition & Action)** | Q2. 看到了，看得懂嗎？文字好讀、無障礙嗎？ | axe-core (WCAG) + 中文句長/對比度 | `readability_score` |
| **B. 認知與行動 (Cognition & Action)** | Q3. 理解了會採取行動嗎？能否完成關鍵任務？ | Playwright driven by a Claude Code subagent (fresh-user persona) | `action_score` |

Pass criteria: **every measured score ≥ 80**. Iteration budget: **3 rounds** by default.

**Q3 is opt-in.** By default this skill runs only Q1+Q2+Q4 (the cheap script-based dimensions). Q3 is the agent-simulation dimension and only runs when the user explicitly asks for it — phrasing like "test if a user can actually finish the booking flow", "run the agent simulation", "do a real-user test", "include Q3", "all four dimensions", "full eval". When the user just says "evaluate the design" or "audit the UX" without that level of specificity, **don't** dispatch the subagent — answer them with the three measured dimensions and offer Q3 as a follow-up.

## When this skill runs

The skill expects:
- A **target** — either a local path served via static server, or an `http(s)://` URL
- A **primary user goal** — a sentence describing the most important task on the site (e.g. "註冊會員並預約一堂伸展瑜伽課"). Required for the report header; required by the Q3 subagent if the user opts in to Q3. If the user opts in to Q3 and doesn't volunteer a goal, ask before running.
- (Optional) **key element selectors** — the CTAs / hero / primary content that should win attention. If not given, infer from the page (largest button, hero heading) and confirm.

## High-level workflow

```
[setup once] → [iter-N] run_eval.py runs Q1+Q2+Q4 (parallel subprocesses)
                                  ‖
                  (opt-in) Claude dispatches Q3 subagent (parallel)
                                  ↓
                    aggregate → report.md + scores
                                  ↓
            all measured ≥ 80? ──yes──→ final report, done
                  │ no
                  ↓
              fix-plan.md (prioritized, grouped by file)
                  ↓
            Claude applies edits with Edit/Write
                  ↓
              git commit "design-eval: iter-N fixes"
                  ↓
                 N+1 (up to 3) ─────────────────┘
```

Q1, Q2, Q4 are pure scripts and run inside `run_eval.py` as parallel subprocesses — these are the **default** evaluation. Q3 (agent-simulation) is **opt-in**; it needs a Claude-class agent in the loop and runs as a Claude Code subagent dispatched in parallel with `run_eval.py`. `run_eval.py` does NOT launch Q3 itself. When the user opts in, dispatch the subagent first (it runs in the background) and then start `run_eval.py`; the report aggregates whatever `result.json` files end up on disk.

## Step-by-step

### 0. Setup (first run only)

Run `scripts/setup.sh` from the skill directory. It:
- Creates `~/.cache/website-design-eval/venv` (a Python 3.11 venv kept across runs)
- Installs `playwright`, `torch`, `deepgaze_pytorch`, `opencv-python`, `axe-playwright-python`, `Pillow`, `numpy`
- Installs Chromium for Playwright
- Downloads DeepGaze IIE pretrained weights into `~/.cache/website-design-eval/weights/`

If setup fails on `deepgaze_pytorch` (e.g. on a machine without enough disk for torch), the saliency step will automatically fall back to OpenCV `StaticSaliencyFineGrained` and the report will note the degradation. Don't silently mask this — surface it in the final report so the user knows the saliency numbers are weaker.

**Q3 runs via subagent, not via API key.** Step 3 is the only step that needs an LLM in the loop, and instead of consuming a separate `ANTHROPIC_API_KEY`, this skill dispatches a Claude Code subagent that drives Playwright itself. The subagent re-uses the calling session's auth and writes outputs into the same `step3-agent/` directory the orchestrator expects, so scoring and reporting are unchanged. The brief template + constraints are in `references/step3-subagent.md` — read that file before dispatching the subagent.

### 1. Choose targets

If the user gives a local directory (e.g. a static-site folder containing `index.html`), start a static server in the background:

```bash
python3 -m http.server 8765 --directory <dir> &
SERVER_PID=$!
```

Use `http://localhost:8765/` as the base URL. **Always kill the server in a `trap` or at the end** — orphaned servers cause the next run to bind a different port and produce confusing results.

Decide which pages to evaluate. For a small marketing site, every distinct top-level page (e.g. `/index.html`, `/booking.html`). For a larger app, ask the user which 2–4 pages matter most.

### 2. Run iteration N

**Default (Q3 NOT included):** just run the orchestrator. Q1+Q2+Q4 cover the cheap, automated dimensions and produce a useful report on their own.

```bash
"$VENV/bin/python" scripts/run_eval.py \
  --base-url http://localhost:8765 \
  --pages /index.html /booking.html \
  --goal "註冊會員並預約一堂伸展瑜伽課" \
  --key-selectors '.btn--primary, h1, .hero__title' \
  --workspace .design-eval \
  --iter 1
```

The report renders Q3 as `(not measured)` when no `step3-agent/result.json` exists. That's fine and expected — the report still passes/fails on the three measured dimensions.

**Opt-in: also run Q3 (agent simulation).** Only do this if the user explicitly asks — Q3 spends a subagent's tokens, takes a few minutes, and is most useful for sites with a non-trivial flow worth simulating. When opted in, dispatch the subagent **in parallel** with `run_eval.py`:

1. Read `references/step3-subagent.md` for the brief template; fill in the `{{...}}` placeholders for the site (base URL, goal, start page, output dir, ideal steps).
2. Dispatch via the `Agent` tool with `subagent_type: general-purpose` and `run_in_background: true` — *in the same message* as launching `run_eval.py` in background, so they run concurrently.
3. Wait for both to finish. The subagent writes `step3-agent/{trajectory.jsonl, final.png, result.json}` into the same `iter-N/` dir.
4. **Always recompute Q3's score** with `score.action_score()` after the subagent returns — subagents sometimes miscount steps or miscategorize dead ends; trust the recomputation. If it differs from what the subagent self-reported, overwrite `result.json`.
5. If `run_eval.py` finished before the subagent, re-run it once Q3 is on disk — it's cheap (other `result.json` files already exist) and refreshes `report.md` with Q3 included.

This produces `.design-eval/iter-1/`:

```
iter-1/
├── step1-saliency/
│   ├── <page>.heatmap.png        # raw saliency heatmap
│   ├── <page>.overlay.png        # heatmap blended with screenshot
│   └── result.json               # { saliency_on_key, top_regions, score }
├── step2-readability/
│   ├── axe-<page>.json           # raw axe-core output
│   ├── readability-<page>.json   # sentence/paragraph stats, contrast failures
│   └── result.json               # { wcag_critical, wcag_serious, avg_sentence_chars, score }
├── step3-agent/
│   ├── trajectory.jsonl          # one line per agent step (action + screenshot path)
│   ├── final.png                 # last screenshot
│   └── result.json               # { goal_completed, steps_taken, dead_ends, score }
├── step4-consistency/
│   ├── styles-<page>.json        # all (selector, prop, value) tuples
│   └── result.json               # { unique_colors, unique_font_sizes, token_coverage, score }
├── screenshots/                  # full-page baseline shots per page
│   └── <page>.png
└── report.md                     # human-readable rollup; scores at top
```

`run_eval.py` runs the four steps **in parallel** (subprocesses) since they're independent. If one crashes, the others still produce results — the report flags missing dimensions explicitly rather than silently scoring 0.

### 3. Read the report

Open `.design-eval/iter-N/report.md` and check the scores table at the top. Don't skim — for any score below 80, read the per-step `result.json` and the linked artefacts (axe violations, agent trajectory, etc.) before writing the fix plan. Generic fixes from the score alone tend to be wrong.

### 4. Generate `fix-plan.md`

Write `.design-eval/iter-N/fix-plan.md` with this structure:

```markdown
# Fix plan — iteration N

## Scores
| Q | Score | Δ vs prev | Action |
|---|------:|---------:|--------|
| Q1 saliency | 62 | — | fix |
| Q2 readability | 71 | — | fix |
| Q3 action | 88 | — | keep |
| Q4 consistency | 54 | — | fix (priority) |

## Prioritized changes
Order by: (a) lowest score first, (b) within a score, fixes that affect multiple dimensions first.

### 1. styles.css — collapse color palette to design tokens
**Targets:** Q4 (consistency), Q1 (saliency)
**Why:** Step 4 found 47 unique colors across the two pages; only 12 are used more than once. CTAs in `booking.html` use a different blue than `index.html` (#2C7A8E vs #4F6B82), which dilutes attention from the primary action (Q1 score 62: hero gets 31% saliency mass, booking CTA gets 4%).
**Change:** Replace ad-hoc hex values in `styles.css` with the existing `--color-primary*` tokens. Specific lines: …

### 2. booking.html — shorten signup form labels
**Targets:** Q2 (readability)
**Why:** axe found 3 `label` violations on the booking form; avg Chinese sentence length on this page is 41 chars (target ≤ 28 for body copy). Long form hints push the submit button below the fold on 1366×768.
**Change:** …
```

Each entry must name the file(s), the targeted question(s), the **why** (citing concrete numbers from the artefacts), and the **change** in enough detail that you can apply it without re-reading the artefact.

### 5. Apply fixes

Apply the fix plan with the regular Edit/Write tools. Don't batch-edit unrelated things — stay strictly within the plan, so the next iteration's score delta tells you whether the fix actually worked.

After fixes, commit:

```bash
git add -A && git commit -m "design-eval: iter-N fixes (Q1/Q2/Q4)"
```

This commit is the safety net. If iteration N+1 scores get *worse*, revert to it.

### 6. Re-run

Bump `--iter` and run `run_eval.py` again. Compare scores in `.design-eval/iter-(N+1)/report.md`:

- All four ≥ 80 → write `.design-eval/final-report.md` (see template) and stop.
- Any score went *down* → check whether the fix introduced a regression. Revert the iteration's commit if so.
- Some still < 80 but trending up → write iter-(N+1) fix plan, continue.
- N+1 == 3 and still failing → write final report honestly, listing what didn't reach 80 and why. Don't fake the numbers.

## The final report

`.design-eval/final-report.md` must include:

1. **Score table**: iter-0 vs final (delta per question).
2. **Before/after screenshots**: side-by-side per page. The orchestrator saves baseline shots in `iter-1/screenshots/`; for "after", use the latest iteration's `screenshots/`.
3. **Changes log**: for each iteration, a bullet list of the files touched and the fix-plan items applied (just paste the section headings).
4. **Honest assessment**: which questions reached 80, which didn't, and the reason. If saliency fell back to OpenCV, say so here.
5. **Next steps**: what a human could do that the automated loop couldn't (e.g. content rewrite, photography, brand decisions).

Use `assets/final-report-template.md` as the starting structure.

## What to avoid

- **Don't game the scores.** If Q4 (consistency) is failing because the site genuinely uses many colors as part of its style, the right answer is to push back to the user with that observation, not to delete colors until the metric passes.
- **Don't dispatch Q3 unprompted.** Q3 is opt-in. If the user just says "evaluate the design", run the three default dimensions and offer Q3 as a follow-up — `"Want me to also run the agent simulation? It actually attempts the booking flow as a fresh user; takes a few minutes and burns subagent tokens."` Don't quietly burn the budget.
- **Don't apply 20 fixes per iteration.** 3–6 well-targeted changes per round let you actually attribute score deltas to fixes. Big batches make the loop unscientific.
- **Don't run iter-3 if iter-2 already passes.** Stop early.
- **Don't quietly drop the DeepGaze fallback notice.** A user who reads "Q1: 84/100" without knowing the saliency map came from OpenCV is being misled.

## Pointers

- `scripts/run_eval.py` — orchestrator for Q1+Q2+Q4 (Q3 is dispatched separately as a subagent)
- `scripts/step1_saliency.py` — DeepGaze IIE + key-element overlap; OpenCV fallback
- `scripts/step2_readability.py` — axe-core via Playwright + Chinese sentence/contrast
- `scripts/step4_consistency.py` — getComputedStyle aggregation + token coverage
- `scripts/score.py` — score formulas and combining logic; **read this before tweaking thresholds**. `action_score()` is what you use to recompute Q3 after the subagent returns.
- `references/scoring.md` — the math behind each score, and what "80" actually means
- `references/setup.md` — manual setup if `setup.sh` fails
- `references/fix-loop.md` — patterns for writing good fix plans (with examples)
- `references/step3-subagent.md` — **Q3 brief template** (subagent persona, action vocabulary, output schema, what counts as a dead-end). Read before dispatching the Q3 subagent.
- `assets/final-report-template.md` — final report scaffold
