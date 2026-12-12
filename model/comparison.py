"""Compare the engine with a discount-only approval rule on a fixed grid of synthetic deals.

The discount-only rule is the common deal-desk practice: a deal within the rep's
discount authority for its term is approved, and a deal above it is fixed by
pulling the discount back to the limit. Both approaches are scored with the same
four rules, so the comparison measures what each one catches and fixes.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Literal, cast

import pandas as pd

from model.economics import (
    DealStatus,
    compute_unit_economics,
    evaluate_guardrails,
    overage_floor,
    recommend_fix,
)
from model.scenario import Scenario

DISCOUNTS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40)
USAGE_VS_ALLOWANCE = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
OVERAGE_VS_FLOOR = (0.6, 0.8, 1.0, 1.2, 1.5)
TERMS: tuple[Literal[12, 24, 36], ...] = (12, 24, 36)


@dataclass(frozen=True)
class ComparisonSummary:
    deals: int
    rule_approved_pct: float
    rule_approved_below_target_pct: float
    rule_approved_below_target_at_2x_pct: float
    rule_approved_below_floor_pct: float
    rule_approved_below_floor_at_2x_pct: float
    flagged: int
    rule_fix_clears_pct: float
    engine_fix_clears_pct: float
    engine_fix_left_payback_pct: float
    rule_fix_median_price_change_pct: float
    engine_fix_median_price_change_pct: float
    agreement_pct: float
    agreement_within_allowance_pct: float


def deal_grid(scenarios: dict[str, Scenario]) -> pd.DataFrame:
    """Score every grid deal under both approaches. One row per deal."""
    rows = []
    for s in scenarios.values():
        policy, costs, cohort = s.policy, s.costs, s.cohort
        floor_rate = overage_floor(costs, policy.target_gm_pct)
        for disc, usage, ovg, term in itertools.product(DISCOUNTS, USAGE_VS_ALLOWANCE, OVERAGE_VS_FLOOR, TERMS):
            mult = min(3.0, max(0.5, ovg * floor_rate / s.deal.overage_unit_price))
            base = s.deal.model_copy(
                update={
                    "contract_discount_pct": disc,
                    "contract_term_months": term,
                    "overage_multiplier": round(mult, 4),
                }
            )
            terms = base.model_copy(update={"actual_monthly_units": base.total_included_units * usage})
            at_2x = terms.model_copy(update={"actual_monthly_units": terms.actual_monthly_units * 2})
            limit = policy.standard_discount_limit(term)
            engine = evaluate_guardrails(terms, costs, policy, cohort)
            rule_approves = disc <= limit + 1e-9

            capped = terms.model_copy(update={"contract_discount_pct": min(disc, limit)})
            rule_fix = evaluate_guardrails(capped, costs, policy, cohort)
            engine_fix = recommend_fix(terms, costs, policy, cohort)
            acv = engine.economics.pricing.net_acv
            rows.append(
                {
                    "preset": s.name,
                    "discount": disc,
                    "usage_vs_allowance": usage,
                    "overage_vs_floor": ovg,
                    "term": term,
                    "gm": engine.economics.gross_margin_pct,
                    "gm_at_2x": compute_unit_economics(at_2x, costs).gross_margin_pct,
                    "engine_compliant": engine.status is DealStatus.COMPLIANT,
                    "rule_approves": rule_approves,
                    "rule_fix_compliant": rule_fix.status is DealStatus.COMPLIANT,
                    "engine_fix_compliant": engine_fix.clears_policy,
                    "engine_fix_left_payback": [c.code for c in engine_fix.unresolved] == ["PAY-01"],
                    "rule_fix_price_change": rule_fix.economics.pricing.net_acv / acv - 1,
                    "engine_fix_price_change": engine_fix.result.economics.pricing.net_acv / acv - 1,
                }
            )
    return pd.DataFrame(rows)


def summarize(grid: pd.DataFrame, target_gm: float = 0.75, floor_gm: float = 0.65) -> ComparisonSummary:
    approved = grid[grid["rule_approves"]]
    flagged = grid[~grid["engine_compliant"]]
    within = grid[grid["usage_vs_allowance"] <= 1.0]

    def pct(mask: pd.Series) -> float:
        return float(mask.mean()) if len(mask) else 0.0

    return ComparisonSummary(
        deals=len(grid),
        rule_approved_pct=pct(grid["rule_approves"]),
        rule_approved_below_target_pct=pct(approved["gm"] < target_gm - 1e-9),
        rule_approved_below_target_at_2x_pct=pct(approved["gm_at_2x"] < target_gm - 1e-9),
        rule_approved_below_floor_pct=pct(approved["gm"] < floor_gm),
        rule_approved_below_floor_at_2x_pct=pct(approved["gm_at_2x"] < floor_gm),
        flagged=len(flagged),
        rule_fix_clears_pct=pct(flagged["rule_fix_compliant"]),
        engine_fix_clears_pct=pct(flagged["engine_fix_compliant"]),
        engine_fix_left_payback_pct=pct(flagged["engine_fix_left_payback"]),
        rule_fix_median_price_change_pct=float(cast(float, flagged["rule_fix_price_change"].median())),
        engine_fix_median_price_change_pct=float(cast(float, flagged["engine_fix_price_change"].median())),
        agreement_pct=pct(grid["rule_approves"] == grid["engine_compliant"]),
        agreement_within_allowance_pct=pct(within["rule_approves"] == within["engine_compliant"]),
    )
