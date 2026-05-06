# Step 3 — subagent brief

Q3 is the only step that needs a Claude-class agent in the loop (read
screenshot → decide action → click → repeat). Instead of writing a script
that pumps an API key, the skill **dispatches a Claude Code subagent and
asks it to BE the agent** — it drives Playwright, logs each action, and
writes outputs into `<workspace>/iter-N/step3-agent/`. The orchestrator's
report aggregator picks up `step3-agent/result.json` from disk after the
subagent finishes; no extra wiring needed.

## Why constraints matter

The whole point of Q3 is "could a fresh user finish the goal flow?". A
subagent that reads the page source already knows what to click — its
trajectory is then meaningless. So we give it a fresh-user persona and
restrict it to the same primitives the script uses. Whether the constraints
are honored is partly trust, but the action vocabulary and the screenshot-only
rule make cheating obvious in the trajectory log.

## How to invoke

Spawn one subagent (`Agent` tool, `subagent_type: general-purpose`) with the
brief below. Adapt the variables at the top to the user's site/goal. The
brief is intentionally explicit about output paths and schemas — the
orchestrator's scoring depends on those exact filenames.

## Brief template

Replace `{{...}}` placeholders before sending.

```
You are roleplaying as a curious first-time visitor to {{SITE_DESCRIPTION}}.
Your goal is to: **{{GOAL}}**. Act like a real user — read what's on the
page, decide what to click, try to finish the flow.

## Setup
- Static server is running at `{{BASE_URL}}`
- Pages: {{PAGES}}
- Start at `{{START_PAGE}}`

## Hard rules (this is an evaluation — don't shortcut)
1. Do NOT read the page source (no cat/grep/Read on project files). You only have the browser.
2. Decide each action from the screenshot only (accessibility tree is OK; raw HTML is not).
3. Each action is one of: goto, click, fill, select, done, give_up. Take a screenshot after each before deciding the next.
4. Cap yourself at 12 steps. If you can't finish, mark give_up and report why.

## Tooling
Use the venv's Python: `~/.cache/website-design-eval/venv/bin/python`. Write a
small Playwright driver in /tmp/. Headless Chromium, viewport 1366×850. Save
each screenshot as `step-NN.png` in the output dir.

## Required outputs (orchestrator scores from these — schemas matter)

`{{OUT_DIR}}/trajectory.jsonl` — one JSON per line, one line per step:
{"step": 1, "decision": {"action": "click", "target_idx": 0, "rationale": "..."}, "screenshot": "step-01.png"}
- target_idx omitted for goto/done/give_up
- text required for fill/select/goto

`{{OUT_DIR}}/final.png` — last screenshot

`{{OUT_DIR}}/result.json`:
{"score": <int>, "goal": "{{GOAL}}", "goal_completed": true|false, "steps_taken": <int>,
 "dead_ends": <int>, "ideal_steps": {{IDEAL_STEPS}}, "max_steps": 12, "model": "subagent (claude-code)"}

## Score formula (from `scripts/score.py::action_score`)
- not completed: max(0, 40 - 10 * dead_ends)
- completed:    max(50, min(100, 100 - 5 * step_overshoot - 8 * dead_ends))
  where step_overshoot = max(0, steps_taken - {{IDEAL_STEPS}})

## What counts as a dead_end
- Clicked something hoping to advance, landed wrong, had to back out
- Filled wrong field and had to redo
- Action errored (validation failed, click missed)
NOT dead ends: scrolling, extra screenshots, intermediate fills.

## What counts as goal_completed=true
The page must show a confirmation state (success card, confirmation toast,
"thank you" page — something unambiguous that the goal is done).

## Test data (use these — don't make up values that might fail validation)
{{TEST_DATA}}

## When done, report back
1. Goal completed? (yes/no)
2. Steps taken
3. Dead ends — what they were and what they say about the design
4. Other UX friction worth flagging that didn't quite count as a dead end
5. Confirm the three output paths exist

Keep the report under ~250 words.
```

## After the subagent returns

The subagent should have written `result.json` with a self-computed score —
**recompute it yourself** with `score.action_score()` to verify. Subagents
sometimes miscount steps or miscategorize dead ends:

```python
import sys; sys.path.insert(0, '/Users/<user>/.claude/skills/website-design-eval/scripts')
from score import action_score
print(action_score(goal_completed=True, steps_taken=10, dead_ends=0, ideal_steps=6))
```

If the recomputed score differs, trust the recomputation and update
`result.json` to match. The trajectory.jsonl is the source of truth for
what happened; result.json is just the rollup.

## Caveats worth knowing (and noting in the final report when relevant)

- The "no source-code peeking" rule is honor-system. A subagent that grepped
  the HTML knows what to click in advance and its trajectory is meaningless.
  This is why the brief is explicit: the constraint, the action vocabulary,
  and the screenshot-only rule together make cheating obvious in the
  trajectory log.
- Subagent model identity isn't pinned. Whatever model is powering the
  calling Claude Code session also powers the subagent. If you re-run later
  on a different model, expect ±5 score variance even on the same site.
- The subagent self-reports `score`, `steps_taken`, and `dead_ends`. **Always
  recompute** with `score.action_score()` and trust the recomputation —
  subagents miscount sometimes, especially on steps that they retried.
