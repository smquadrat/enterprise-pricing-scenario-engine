"""Print how the engine compares with a discount-only approval rule.

Run from the repository root:

    python scripts/compare_rules.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from model import load_scenarios  # noqa: E402
from model.comparison import deal_grid, summarize  # noqa: E402
from model.tiers import format_pct  # noqa: E402


def main() -> None:
    grid = deal_grid(load_scenarios(ROOT / "scenarios"))
    s = summarize(grid)
    rows = [
        ("Synthetic deals scored", f"{s.deals:,}"),
        ("Approved by the discount rule", format_pct(s.rule_approved_pct)),
        ("Of those, under the 75% margin target", format_pct(s.rule_approved_below_target_pct)),
        ("Of those, under the 75% target after usage doubles", format_pct(s.rule_approved_below_target_at_2x_pct)),
        ("Of those, under the 65% margin floor", format_pct(s.rule_approved_below_floor_pct)),
        ("Of those, under the 65% floor after usage doubles", format_pct(s.rule_approved_below_floor_at_2x_pct)),
        ("Deals outside policy under the four rules", f"{s.flagged:,}"),
        ("Of those, cleared by capping the discount", format_pct(s.rule_fix_clears_pct)),
        ("Of those, cleared by the engine's fix", format_pct(s.engine_fix_clears_pct)),
        ("Of those, left with only a payback breach after the fix", format_pct(s.engine_fix_left_payback_pct)),
        ("Median net price change, discount cap", format_pct(s.rule_fix_median_price_change_pct)),
        ("Median net price change, engine's fix", format_pct(s.engine_fix_median_price_change_pct)),
        ("Deals where both approaches agree", format_pct(s.agreement_pct)),
        ("Agreement when usage is within the allowance", format_pct(s.agreement_within_allowance_pct)),
    ]
    width = max(len(r[0]) for r in rows)
    for label, value in rows:
        print(f"{label:<{width}}  {value:>8}")


if __name__ == "__main__":
    main()
