"""Step 2 — Q2: 看到了，看得懂嗎？

Two parts per page:
  - WCAG via axe-core (axe-playwright-python)
  - Chinese readability proxy: avg sentence length (chars), paragraph length,
    and contrast failures (which axe also flags but we count separately).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

# Chinese sentence terminators + western fallback
SENT_RE = re.compile(r"[。！？!?\n]+")


async def evaluate_page(base_url: str, page_path: str, out_dir: Path):
    from playwright.async_api import async_playwright
    from axe_playwright_python.async_playwright import Axe

    page_name = page_path.strip("/").replace("/", "_") or "index"
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 1366, "height": 850})
        page = await ctx.new_page()
        url = base_url.rstrip("/") + page_path
        await page.goto(url, wait_until="networkidle")

        axe = Axe()
        axe_result = await axe.run(page)
        # axe_result.response is the raw dict
        raw = axe_result.response if hasattr(axe_result, "response") else axe_result
        with open(out_dir / f"axe-{page_name}.json", "w") as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)

        violations = raw.get("violations", [])
        counts = {"critical": 0, "serious": 0, "moderate": 0, "minor": 0}
        contrast_failures = 0
        for v in violations:
            impact = v.get("impact") or "minor"
            n = len(v.get("nodes", []))
            counts[impact] = counts.get(impact, 0) + n
            if v.get("id") == "color-contrast":
                contrast_failures += n

        body_text = await page.evaluate(
            """() => {
                const blacklist = new Set(['SCRIPT','STYLE','NOSCRIPT']);
                const out = [];
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                let n;
                while ((n = walker.nextNode())) {
                  if (blacklist.has(n.parentNode.tagName)) continue;
                  const t = n.nodeValue.trim();
                  if (t) out.push(t);
                }
                return out.join('\\n');
            }"""
        )
        await browser.close()

    sentences = [s.strip() for s in SENT_RE.split(body_text) if s.strip()]
    sent_lens = [len(s) for s in sentences] or [0]
    avg_sent = sum(sent_lens) / len(sent_lens)
    paragraphs = [p.strip() for p in body_text.split("\n") if p.strip()]
    para_lens = [len(p) for p in paragraphs] or [0]
    avg_para = sum(para_lens) / len(para_lens)

    readability = {
        "avg_sentence_chars": round(avg_sent, 1),
        "max_sentence_chars": max(sent_lens),
        "avg_paragraph_chars": round(avg_para, 1),
        "sentence_count": len(sentences),
        "wcag": counts,
        "contrast_failures": contrast_failures,
    }
    with open(out_dir / f"readability-{page_name}.json", "w") as f:
        json.dump(readability, f, indent=2, ensure_ascii=False)
    return page_name, readability


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--pages", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).parent))
    from score import readability_score  # type: ignore

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    per_page = []
    for path in args.pages:
        name, r = await evaluate_page(args.base_url, path, out_dir)
        per_page.append({"page": path, **r})

    total = {
        "wcag_critical": sum(p["wcag"]["critical"] for p in per_page),
        "wcag_serious": sum(p["wcag"]["serious"] for p in per_page),
        "wcag_moderate": sum(p["wcag"]["moderate"] for p in per_page),
        "wcag_minor": sum(p["wcag"]["minor"] for p in per_page),
        "contrast_failures": sum(p["contrast_failures"] for p in per_page),
        "avg_sentence_chars": round(
            sum(p["avg_sentence_chars"] for p in per_page) / max(1, len(per_page)), 1
        ),
    }
    score = readability_score(
        total["wcag_critical"],
        total["wcag_serious"],
        total["wcag_moderate"],
        total["avg_sentence_chars"],
        total["contrast_failures"],
    )
    result = {"score": score, **total, "pages": per_page}
    with open(out_dir / "result.json", "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(json.dumps({"step": "Q2", **result}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
