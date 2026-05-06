# Scoring formulas

All four scores are 0–100. The threshold for "production-acceptable" is **80**.
Below 80 means a real human would notice the problem; below 60 means a real
human would bounce or fail their task.

## Q1 — saliency (`saliency_score`)

```
score = 100 * saliency_on_key − 30 * top_peak_outside_ratio + 25
        ↑ clamped to [0, 100]
```

- `saliency_on_key`: fraction (0–1) of total predicted-attention mass that
  falls inside the union of bounding boxes for `--key-selectors`. A perfectly
  focused page would put 100% of attention on the right things. Realistically,
  a great hero scores ~0.55–0.70 (most attention on hero, but viewers still
  scan logo / nav / chrome).
- `top_peak_outside_ratio`: of the top-3 saliency peaks, how many fall outside
  the key elements. Penalty for "your hero is fine but the carousel/animation
  is screaming louder".
- The +25 floor exists because saliency scoring is noisy at the low end —
  even the best designs rarely exceed 0.75 saliency-on-key in absolute terms.
  Without the floor, a perfectly fine hero would land at ~55, which doesn't
  match human judgement. **80 here means: the right things win, with no major
  attention thieves.**

## Q2 — readability (`readability_score`)

Starts at 100 and subtracts:
- 12 per WCAG `critical` violation
- 6 per WCAG `serious` violation
- 2 per WCAG `moderate` violation
- 4 per `color-contrast` failure (counted separately because contrast is
  often the single biggest blocker for real users)
- For Chinese body copy, 1 point per character of average sentence length
  past 28 (capped at 20 points). 28 is a rough upper bound where 中文 readers
  can hold the sentence in working memory; past 35 it starts to feel wall-of-text.

**80 here means: a few moderate issues, no critical/serious blockers, prose
isn't running on.**

## Q3 — action (`action_score`)

Two paths:
1. **Goal not completed**: `score = max(0, 40 - 10 * dead_ends)`. Capped at 40
   because a flow that fails is fundamentally broken — the question is just
   "how broken".
2. **Goal completed**: `score = max(50, 100 - 5 * step_overshoot - 8 * dead_ends)`.
   `step_overshoot = max(0, steps_taken - ideal_steps)`. So a 2-overshoot, 0
   dead ends → 90. A 0-overshoot, 1 dead end → 92.

`ideal_steps` defaults to 6 — tune via `--ideal-steps`. For a typical "click
CTA → fill 3-field form → confirm" flow, 6 is reasonable.

**80 here means: completed within ~4 steps of ideal with at most 2 dead ends.**

## Q4 — consistency (`consistency_score`)

Starts at 100 and subtracts:
- `2 * max(0, unique_colors - 16)`
- `3 * max(0, unique_font_sizes - 10)`
- `8 * max(0, unique_font_families - 3)` (font families are far more visually
  jarring than extra colors)
- `30 * (1 - token_coverage)` — design tokens are the single strongest
  signal that the visual language is intentional rather than ad-hoc.

The "≤ 16 colors" target is for a **small marketing site**. A complex
dashboard might legitimately need 25; if the user pushes back here, raise
the threshold and re-score.

**80 here means: a finite, intentional palette mostly driven by tokens.**

## Why these specific cutoffs

The thresholds came from running the pipeline on a few small reference
sites (high-quality marketing pages and intentionally degraded versions of
them). The intent is "80 = passes basic professional eye-test", not "80 =
follows an academic standard". When in doubt, look at the artefacts, not the
score — the score exists to focus attention, not to replace judgement.
