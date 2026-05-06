"""Score formulas — all return 0..100.

Single source of truth for thresholds. Tweak here, not in the step scripts.
A score of 80 means "production-acceptable but not great"; 90+ means "good".
See references/scoring.md for derivations.
"""
from __future__ import annotations


def saliency_score(saliency_on_key: float, top_region_outside_ratio: float) -> int:
    """Q1.

    saliency_on_key: fraction (0..1) of total saliency mass falling inside the
        union of key-element bounding boxes.
    top_region_outside_ratio: fraction (0..1) of the top-3 saliency peaks that
        lie *outside* any key element. Penalty: peaks pulling attention away.
    """
    base = 100 * saliency_on_key
    penalty = 30 * top_region_outside_ratio
    return max(0, min(100, round(base - penalty + 25)))  # +25 baseline floor — see scoring.md


def readability_score(
    wcag_critical: int,
    wcag_serious: int,
    wcag_moderate: int,
    avg_sentence_chars: float,
    contrast_failures: int,
) -> int:
    """Q2. Lower is worse for every input."""
    s = 100
    s -= 12 * wcag_critical
    s -= 6 * wcag_serious
    s -= 2 * wcag_moderate
    s -= 4 * contrast_failures
    # Chinese body copy: aim ≤ 28 chars/sentence; penalize linearly past that.
    if avg_sentence_chars > 28:
        s -= min(20, int(avg_sentence_chars - 28))
    return max(0, min(100, s))


def action_score(goal_completed: bool, steps_taken: int, dead_ends: int, ideal_steps: int) -> int:
    """Q3. The agent either completed the goal or didn't."""
    if not goal_completed:
        # Partial credit for getting close: every dead end is 10pts off a 40 cap.
        return max(0, 40 - 10 * dead_ends)
    # Completed. Efficiency component: how close to ideal step count.
    overshoot = max(0, steps_taken - ideal_steps)
    return max(50, min(100, 100 - 5 * overshoot - 8 * dead_ends))


def consistency_score(
    unique_colors: int,
    unique_font_sizes: int,
    unique_font_families: int,
    token_coverage: float,
) -> int:
    """Q4.

    token_coverage: fraction (0..1) of computed style values that match a
        :root CSS variable (i.e. are using design tokens, not ad-hoc values).
    """
    s = 100
    # Reasonable upper bounds for a small marketing site:
    s -= max(0, unique_colors - 16) * 2
    s -= max(0, unique_font_sizes - 10) * 3
    s -= max(0, unique_font_families - 3) * 8
    s -= int((1 - token_coverage) * 30)
    return max(0, min(100, s))


PASS_THRESHOLD = 80


def all_pass(scores: dict) -> bool:
    return all(scores.get(k, 0) >= PASS_THRESHOLD for k in ("Q1", "Q2", "Q3", "Q4"))
