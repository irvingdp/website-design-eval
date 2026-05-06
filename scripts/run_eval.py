"""Orchestrator: runs all 4 steps for one iteration, writes report.md.

Steps run as parallel subprocesses since they don't share state. If any one
fails, the others still produce results — the report flags the missing
dimension explicitly rather than scoring 0 silently.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PY = sys.executable  # the venv's python


def _cmd_step(name: str, *args: str) -> list[str]:
    return [PY, str(SCRIPT_DIR / name), *args]


async def run_subprocess(name: str, cmd: list[str], log_path: Path) -> dict:
    """Spawn a step, tee its stdout/stderr to log_path. Returns {ok, returncode, last_line}."""
    log_f = open(log_path, "w")
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    last_line = ""
    assert proc.stdout is not None
    async for raw in proc.stdout:
        line = raw.decode(errors="replace")
        log_f.write(line)
        log_f.flush()
        line = line.strip()
        if line:
            last_line = line
    rc = await proc.wait()
    log_f.close()
    return {"step": name, "ok": rc == 0, "rc": rc, "last": last_line, "log": str(log_path)}


def _take_baseline_screenshots(base_url: str, pages: list[str], shot_dir: Path):
    """Synchronous wrapper around a tiny Playwright script — captures full-page baselines."""
    import subprocess
    code = (
        "import asyncio, sys; from playwright.async_api import async_playwright;\n"
        "async def main(base, pages, out):\n"
        "  from pathlib import Path; Path(out).mkdir(parents=True, exist_ok=True)\n"
        "  async with async_playwright() as p:\n"
        "    b = await p.chromium.launch(); ctx = await b.new_context(viewport={'width':1366,'height':850})\n"
        "    for path in pages:\n"
        "      pg = await ctx.new_page(); await pg.goto(base.rstrip('/')+path, wait_until='networkidle')\n"
        "      name = (path.strip('/').replace('/', '_') or 'index') + '.png'\n"
        "      await pg.screenshot(path=str(Path(out)/name), full_page=True)\n"
        "      await pg.close()\n"
        "    await b.close()\n"
        "asyncio.run(main(sys.argv[1], sys.argv[2].split(','), sys.argv[3]))"
    )
    subprocess.check_call([PY, "-c", code, base_url, ",".join(pages), str(shot_dir)])


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _write_report(iter_dir: Path, scores: dict, results: dict, args):
    Q1 = results.get("Q1") or {}
    Q2 = results.get("Q2") or {}
    Q3 = results.get("Q3") or {}
    Q4 = results.get("Q4") or {}

    fallback_note = ""
    if Q1.get("fallback_used"):
        fallback_note = (
            f"\n> ⚠️ Q1 saliency fell back to **{Q1.get('backend')}** (DeepGaze IIE not "
            "available). Treat the Q1 number as a coarse approximation.\n"
        )

    def _row(q: str, name: str) -> str:
        s = scores.get(q)
        if s is None:
            return f"| {q} | {name} | — | (not measured) |"
        return f"| {q} | {name} | {s} | {'✅' if s >= 80 else '❌'} |"

    report = [
        f"# Design eval — iteration {args.iter}",
        "",
        f"Base URL: `{args.base_url}`  ·  Pages: {', '.join(f'`{p}`' for p in args.pages)}",
        f"Goal (Q3): {args.goal}",
        fallback_note,
        "## Scores",
        "",
        "| Q | Question | Score | Pass (≥80)? |",
        "|---|----------|------:|:-----------:|",
        _row("Q1", "眼睛先看哪裡？"),
        _row("Q2", "看到了，看得懂嗎？"),
        _row("Q3", "採取行動了嗎？"),
        _row("Q4", "整體一致嗎？"),
        "",
        "## Q1 — saliency (DeepGaze IIE)",
        f"- Saliency on key elements: **{Q1.get('saliency_on_key_avg','—')}**",
        f"- Top-peak-outside ratio: {Q1.get('top_peak_outside_ratio_avg','—')}",
        f"- Backend: `{Q1.get('backend','—')}`",
        "",
        "## Q2 — readability + WCAG",
        f"- WCAG critical / serious / moderate: **{Q2.get('wcag_critical','—')} / {Q2.get('wcag_serious','—')} / {Q2.get('wcag_moderate','—')}**",
        f"- Contrast failures: {Q2.get('contrast_failures','—')}",
        f"- Avg sentence chars (中文 sentence ≤ 28 ideal): {Q2.get('avg_sentence_chars','—')}",
        "",
        "## Q3 — agent simulation",
        f"- Goal completed: **{Q3.get('goal_completed','—')}**",
        f"- Steps taken / ideal: {Q3.get('steps_taken','—')} / {Q3.get('ideal_steps','—')}",
        f"- Dead ends: {Q3.get('dead_ends','—')}",
        "",
        "## Q4 — visual consistency",
        f"- Unique colors: **{Q4.get('unique_colors','—')}** (≤16 ideal)",
        f"- Unique font sizes: {Q4.get('unique_font_sizes','—')} (≤10 ideal)",
        f"- Unique font families: {Q4.get('unique_font_families','—')} (≤3 ideal)",
        f"- Token coverage: {Q4.get('token_coverage','—')}",
        "",
        "## Artefacts",
        "- step1-saliency/ — heatmap & overlay PNGs, result.json",
        "- step2-readability/ — axe JSONs, readability JSONs, result.json",
        "- step3-agent/ — trajectory.jsonl, screenshots step-NN.png, final.png, result.json",
        "- step4-consistency/ — styles JSONs, result.json",
        "- screenshots/ — full-page baselines per page",
    ]
    (iter_dir / "report.md").write_text("\n".join(report))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--pages", nargs="+", required=True)
    ap.add_argument("--goal", required=True, help="primary user goal — printed in the report header; passed to the Q3 subagent brief")
    ap.add_argument("--key-selectors", required=True, help="comma-separated CSS selectors used by Q1 saliency overlap")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--iter", type=int, required=True)
    ap.add_argument("--skip", nargs="*", default=[], help="step keys to skip, e.g. Q3")
    args = ap.parse_args()

    iter_dir = Path(args.workspace) / f"iter-{args.iter}"
    iter_dir.mkdir(parents=True, exist_ok=True)
    shot_dir = iter_dir / "screenshots"
    _take_baseline_screenshots(args.base_url, args.pages, shot_dir)

    s1_dir = iter_dir / "step1-saliency"
    s2_dir = iter_dir / "step2-readability"
    s3_dir = iter_dir / "step3-agent"
    s4_dir = iter_dir / "step4-consistency"

    tasks = []
    if "Q1" not in args.skip:
        tasks.append(run_subprocess("Q1", _cmd_step(
            "step1_saliency.py",
            "--base-url", args.base_url,
            "--pages", *args.pages,
            "--key-selectors", args.key_selectors,
            "--out", str(s1_dir),
        ), iter_dir / "Q1.log"))
    if "Q2" not in args.skip:
        tasks.append(run_subprocess("Q2", _cmd_step(
            "step2_readability.py",
            "--base-url", args.base_url,
            "--pages", *args.pages,
            "--out", str(s2_dir),
        ), iter_dir / "Q2.log"))
    # Q3 is intentionally NOT launched here. It's dispatched as a Claude Code
    # subagent (see references/step3-subagent.md). The aggregation pass below
    # picks up step3-agent/result.json from disk if it exists.
    if "Q4" not in args.skip:
        tasks.append(run_subprocess("Q4", _cmd_step(
            "step4_consistency.py",
            "--base-url", args.base_url,
            "--pages", *args.pages,
            "--out", str(s4_dir),
        ), iter_dir / "Q4.log"))

    finished = await asyncio.gather(*tasks, return_exceptions=False)

    # Aggregate from result.json files. Two cases:
    #   1. Step ran in this invocation -> finished[] has the rc; if result.json
    #      missing, surface the crash with a pointer to the log.
    #   2. Step didn't run in this invocation (Q3 always; Q1/Q2/Q4 if --skip)
    #      -> read whatever's on disk. Q3's result.json is written by the
    #      subagent dispatched by Claude. Re-running run_eval.py after the
    #      subagent finishes folds Q3 into the report.
    finished_by_step = {f["step"]: f for f in finished}
    all_steps = {"Q1": s1_dir, "Q2": s2_dir, "Q3": s3_dir, "Q4": s4_dir}
    scores = {}
    results = {}
    for step, out_dir in all_steps.items():
        r = _read_json(out_dir / "result.json")
        if r:
            results[step] = r
            scores[step] = r.get("score", 0)
        elif step in finished_by_step:
            f = finished_by_step[step]
            results[step] = {"error": f"no result.json (rc={f['rc']}); see {f['log']}"}
            scores[step] = 0
        # else: step wasn't run AND no result on disk → leave it out of scores
        # entirely so all_pass and the report can render it as "not measured"

    _write_report(iter_dir, scores, results, args)
    summary = {"iter": args.iter, "scores": scores, "all_pass": all(s >= 80 for s in scores.values()) if scores else False}
    (iter_dir / "scores.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
