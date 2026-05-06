# Design eval — final report

**Site:** {{base_url}}  ·  **Pages:** {{pages}}
**Primary user goal (Q3):** {{goal}}
**Iterations run:** {{iterations}} of 3 max
**Outcome:** {{PASSED | DID NOT PASS — see below}}

## Score progression

| Q | Question | iter-0 | iter-1 | … | final | Δ |
|---|----------|-------:|-------:|--:|------:|--:|
| Q1 | 眼睛先看哪裡？ |  |  |  |  |  |
| Q2 | 看到了，看得懂嗎？ |  |  |  |  |  |
| Q3 | 採取行動了嗎？ |  |  |  |  |  |
| Q4 | 整體一致嗎？ |  |  |  |  |  |

> If Q1 used the OpenCV fallback (DeepGaze IIE not installed), say so here.

## Before / after

For each page, embed two images side-by-side: the iter-0 baseline and the
final iteration's screenshot. Use the saved files from
`.design-eval/iter-0/screenshots/` and the latest iteration's `screenshots/`.

```markdown
### `/index.html`
| Before | After |
|---|---|
| ![before](iter-1/screenshots/index.html.png) | ![after](iter-N/screenshots/index.html.png) |
```

## What we changed

For each iteration:

### Iteration 1
- Files touched: `styles.css`, `booking.html`
- Plan items applied:
  - 1. styles.css:402-415 — collapse button colors to one token
  - 2. booking.html — shorten signup form labels
- Score deltas: Q1 +X, Q2 +Y, Q4 +Z
- Surprises: …

### Iteration 2
…

## Honest assessment

- **Reached 80**: Q?, Q?
- **Did not reach 80**: Q?  (why: …)
- Anything that the automated loop genuinely couldn't fix (content rewrite,
  brand decisions, photography, etc.) — list it here so the user knows what
  remains for them to handle manually.

## Next steps for a human

A small list of high-leverage things only a human can decide:
- …
- …
