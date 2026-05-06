"""Step 4 — Q4: 整體看起來一致嗎？

For each page, walks every visible element and reads its computed styles. Aggregates:
  - unique color values (color, background-color, border-color)
  - unique font-size values
  - unique font-family values
  - token coverage: fraction of values that match a CSS custom property defined on :root

A small marketing site should land around: ≤ 16 colors, ≤ 10 font sizes, ≤ 3 families.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from pathlib import Path

COLOR_PROPS = ("color", "background-color", "border-top-color", "border-right-color",
               "border-bottom-color", "border-left-color")
TRANSPARENT = {"rgba(0, 0, 0, 0)", "transparent", ""}


async def scan_page(base_url: str, page_path: str, out_dir: Path):
    from playwright.async_api import async_playwright

    page_name = page_path.strip("/").replace("/", "_") or "index"
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 1366, "height": 850})
        page = await ctx.new_page()
        await page.goto(base_url.rstrip("/") + page_path, wait_until="networkidle")

        data = await page.evaluate(
            """() => {
              const props = ['color','background-color','border-top-color','border-right-color',
                'border-bottom-color','border-left-color','font-size','font-family',
                'border-radius','box-shadow'];
              const rows = [];
              const els = document.querySelectorAll('*');
              for (const el of els) {
                const r = el.getBoundingClientRect();
                if (r.width < 1 || r.height < 1) continue;
                const cs = getComputedStyle(el);
                const row = { tag: el.tagName.toLowerCase() };
                for (const p of props) row[p] = cs.getPropertyValue(p);
                rows.push(row);
              }
              // also harvest custom properties from :root
              const rootCS = getComputedStyle(document.documentElement);
              const tokens = {};
              for (const name of rootCS) {
                if (name.startsWith('--')) tokens[name] = rootCS.getPropertyValue(name).trim();
              }
              return { rows, tokens };
            }"""
        )
        await browser.close()

    with open(out_dir / f"styles-{page_name}.json", "w") as f:
        json.dump(data, f, ensure_ascii=False)
    return page_name, data


_HEX_RE = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$")


def _normalize_color(v: str) -> str:
    """Normalize any color form (hex / rgb / rgba) to canonical 'rgb(R,G,B)' or 'rgba(R,G,B,A)'.

    Without this, the token-coverage calc compares hex literals (from :root)
    against rgb() strings (from getComputedStyle) and never matches — every
    color looks ad-hoc, which silently tanks the Q4 score.
    """
    v = v.strip().lower()
    if v in TRANSPARENT:
        return ""
    v = re.sub(r"\s+", "", v)
    m = _HEX_RE.match(v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            r, g, b = (int(c * 2, 16) for c in h)
            return f"rgb({r},{g},{b})"
        if len(h) == 6:
            r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
            return f"rgb({r},{g},{b})"
        if len(h) == 8:
            r, g, b, a = (int(h[i : i + 2], 16) for i in (0, 2, 4, 6))
            return f"rgba({r},{g},{b},{a/255:.3f})".rstrip("0").rstrip(".")
    return v


def aggregate(all_pages: list[dict]):
    colors = Counter()
    fsizes = Counter()
    families = Counter()
    radii = Counter()
    shadows = Counter()
    token_values = set()

    for d in all_pages:
        for v in d["tokens"].values():
            token_values.add(_normalize_color(v))
        for row in d["rows"]:
            for prop in COLOR_PROPS:
                c = _normalize_color(row.get(prop, ""))
                if c:
                    colors[c] += 1
            fs = row.get("font-size", "").strip()
            if fs:
                fsizes[fs] += 1
            fam = row.get("font-family", "").strip()
            if fam:
                families[fam] += 1
            r = row.get("border-radius", "").strip()
            if r and r != "0px":
                radii[r] += 1
            s = row.get("box-shadow", "").strip()
            if s and s != "none":
                shadows[s] += 1

    all_values_seen = list(colors) + list(fsizes) + list(radii) + list(shadows)
    matched = sum(1 for v in all_values_seen if v in token_values)
    coverage = matched / len(all_values_seen) if all_values_seen else 0.0

    return {
        "unique_colors": len(colors),
        "unique_font_sizes": len(fsizes),
        "unique_font_families": len(families),
        "unique_radii": len(radii),
        "unique_shadows": len(shadows),
        "top_colors": colors.most_common(10),
        "top_font_sizes": fsizes.most_common(10),
        "token_coverage": round(coverage, 3),
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--pages", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).parent))
    from score import consistency_score  # type: ignore

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_data = []
    for path in args.pages:
        _, d = await scan_page(args.base_url, path, out_dir)
        all_data.append(d)

    agg = aggregate(all_data)
    score = consistency_score(
        agg["unique_colors"],
        agg["unique_font_sizes"],
        agg["unique_font_families"],
        agg["token_coverage"],
    )
    result = {"score": score, **agg}
    with open(out_dir / "result.json", "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(json.dumps({"step": "Q4", **result}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
