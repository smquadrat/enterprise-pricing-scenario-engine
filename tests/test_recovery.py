"""Recovery check: plant cases with a known answer and confirm the model returns it.

Close agreement here shows the formulas are wired correctly. It says nothing about
whether the policy thresholds are the right ones.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from model import compute_unit_economics, evaluate_guardrails, load_scenarios, overage_floor
from model.economics import DealStatus, max_discount_for_gm

ROOT = Path(__file__).resolve().parents[1]
PRESETS = load_scenarios(ROOT / "scenarios")
CODING = PRESETS["AI Coding: Seat + Compute"]
VERTICAL = PRESETS["Applied AI: Vertical SaaS"]


def test_margin_converges_to_the_ceiling_formula_at_high_usage():
    # Planted answer: with overage at net rate r, margin tends to 1 - s - c / r.
    terms, costs = CODING.deal, CODING.costs
    c = compute_unit_economics(terms, costs).blended_cost_per_unit
    ceiling = 1 - costs.support_and_se_pct_of_acv - c / terms.net_overage_rate
    huge = terms.model_copy(update={"actual_monthly_units": terms.actual_monthly_units * 10_000})
    assert compute_unit_economics(huge, costs).gross_margin_pct == pytest.approx(ceiling, abs=0.001)


def test_usage_priced_exactly_at_the_floor_earns_exactly_target_margin():
    # Planted answer: at the overage floor, each extra unit adds gross profit at the target margin.
    terms, costs, target = CODING.deal, CODING.costs, CODING.policy.target_gm_pct
    floor = overage_floor(costs, target)
    at_floor = terms.model_copy(update={"overage_multiplier": floor / terms.overage_unit_price})
    more = at_floor.model_copy(update={"actual_monthly_units": at_floor.actual_monthly_units + 1_000})
    a, b = compute_unit_economics(at_floor, costs), compute_unit_economics(more, costs)
    incremental = (b.gross_profit - a.gross_profit) / (b.net_acv - a.net_acv)
    assert incremental == pytest.approx(target, abs=1e-9)


def test_maximum_discount_for_target_lands_on_target():
    # The coding deal cannot reach target through discount at all (its overage is below the
    # floor), so this uses the vertical deal, which has room.
    terms, costs, target = VERTICAL.deal, VERTICAL.costs, VERTICAL.policy.target_gm_pct
    disc = max_discount_for_gm(terms, costs, target)
    assert disc is not None
    hit = terms.model_copy(update={"contract_discount_pct": disc})
    assert compute_unit_economics(hit, costs).gross_margin_pct == pytest.approx(target, abs=1e-6)


def test_hand_built_deal_with_no_caching_or_routing():
    # Planted answer, by hand: 1,000 units x ($2 x 0.85 + $10 x 0.15 = $3.20) x 12 = $38,400 inference cost.
    costs = CODING.costs.model_copy(update={"prompt_cache_hit_rate": 0.0, "small_model_route_pct": 0.0})
    terms = CODING.deal.model_copy(update={"actual_monthly_units": 1_000})
    assert compute_unit_economics(terms, costs).inference_cogs == pytest.approx(38_400)
    assert evaluate_guardrails(terms, costs, CODING.policy).status in set(DealStatus)
