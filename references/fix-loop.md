# Writing good fix plans

A fix plan is the most important artefact in this skill — it's the bridge
between "we measured a problem" and "we made it better". A vague plan
produces vague fixes that don't move scores.

## The 3 properties of a good fix-plan entry

1. **Targeted at a measured problem.** Cite the artefact: "axe found 3
   `label-no-content` violations on `booking.html`", not "form labels could
   be improved".
2. **Names the file(s) and the change.** "Replace the literal `#2C7A8E` on
   line 412 of `styles.css` with `var(--color-primary)`" — not "use design
   tokens for buttons".
3. **Predicts which Q the fix will move.** This is the loop's whole point:
   if you predict "Q2 +5, Q4 +10" and the next iteration shows Q4 unchanged,
   either the fix didn't apply or the metric isn't measuring what you think.
   Track this honestly.

## Anti-patterns

- **"Improve the hero section."** Improve how? Says nothing. The next
  iteration won't know if the fix worked.
- **"Add more whitespace."** Where? Why? How much? Whitespace generally
  doesn't move any of these four scores directly — it might shift saliency
  but only if you can name the element it's giving room to.
- **"Refactor the CSS."** Refactors are a lot of churn for unclear score
  movement. Stay surgical.
- **Bundling 12 changes into one plan.** Pick 3–6. Apply them. Re-measure.
  Without isolation you can't tell what worked.

## Examples

### Good

> ### 1. styles.css:402-415 — collapse button colors to one token
> **Targets:** Q4 (consistency), Q1 (saliency)
> **Why:** Q4 found 47 unique colors; 6 of them are blues differing by
> ≤10 in luminance, used for buttons. Q1 saliency on the booking-page
> CTA is 4% (vs 31% on hero) — partly because the booking CTA's blue
> (#2C7A8E) reads as a different family from the hero CTA (#4F6B82).
> **Change:** Replace the 6 blue button hex values in `styles.css` with
> `var(--color-primary-strong)`. Remove the now-unused custom blues from
> `:root`.
> **Predicted impact:** Q4 +6, Q1 +4.

### Bad

> ### 1. Make the design more consistent
> **Targets:** Q4
> **Why:** Q4 score is low.
> **Change:** Use design tokens.

The bad version reads like an LLM trying to sound competent. The good
version names files, lines, and counts.

## Iteration discipline

After applying a plan, **commit before re-running**. The commit gives the
next iteration a clean baseline and lets you `git diff iter-(N-1)..iter-N`
to attribute score deltas to specific changes. Without commits, attribution
is impossible.

If a fix you predicted to help didn't help — or made things worse — that's
data, not a failure. Keep a `notes.md` next to `fix-plan.md` with one line
per surprising delta. The user reviewing the final report will appreciate
the honesty.
