"""Inference cost, unit economics, model routing and three-year cohort economics.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from model import (
    DealTerms,
    compute_unit_economics,
    simulate_cohort_nrr,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- COGS


def test_blended_unit_cost_with_cache(costs):
    assert costs.effective_input_cost_per_unit == pytest.approx(0.625)
    assert costs.blended_cost_per_unit == pytest.approx(0.90)


def test_unit_economics_pnl(terms, costs):
    e = compute_unit_economics(terms, costs)
    assert e.inference_cogs == pytest.approx(1_500 * 0.90 * 12)  # 16,200
    assert e.infra_cogs == pytest.approx(2_400)
    assert e.support_se_cogs == pytest.approx(0.05 * 78_600)  # 3,930
    assert e.onboarding_amortized == pytest.approx(6_000)
    assert e.total_cogs == pytest.approx(28_530)
    assert e.gross_margin_pct == pytest.approx(50_070 / 78_600)


def test_onboarding_amortizes_over_term(terms, costs):
    t36 = DealTerms.model_validate({**terms.model_dump(), "contract_term_months": 36})
    assert compute_unit_economics(t36, costs).onboarding_amortized == pytest.approx(2_000)


def test_higher_cache_hit_rate_raises_margin(terms, costs):
    low = compute_unit_economics(terms, costs.model_copy(update={"prompt_cache_hit_rate": 0.0}))
    high = compute_unit_economics(terms, costs.model_copy(update={"prompt_cache_hit_rate": 0.9}))
    assert high.gross_margin_pct > low.gross_margin_pct


# ---------------------------------------------------------------- cohort NRR


def test_cohort_year_one_reconciles_to_deal_pnl(terms, costs, cohort):
    e = compute_unit_economics(terms, costs)
    y1 = simulate_cohort_nrr(terms, costs, cohort).table.loc["Year 1"]
    assert y1["Total ARR"] == pytest.approx(e.net_acv)
    assert y1["COGS"] == pytest.approx(e.total_cogs)
    assert y1["Cumulative NRR %"] == pytest.approx(1.0)


def test_cohort_year_two_precision(terms, costs, cohort):
    y2 = simulate_cohort_nrr(terms, costs, cohort).table.loc["Year 2"]
    s, u = 0.9, 1.05
    retained = s * u * (57_600 + 6_000)  # 60,102
    expansion_seats = s * u * 100 * 0.10 * 50 * 0.80 * 12  # 4,536
    overage = s * u * (2_250 - 1_000) * 2.50 * 12  # 35,437.50
    total = retained + expansion_seats + overage
    cogs = s * 2_250 * 0.90 * 0.80 * 12 + s * 2_400 + 0.05 * total  # onboarding fully in year 1
    assert y2["Retained Seat ARR"] == pytest.approx(retained)
    assert y2["Expansion & Usage ARR"] == pytest.approx(expansion_seats + overage)
    assert y2["Total ARR"] == pytest.approx(total)
    assert y2["COGS"] == pytest.approx(cogs)
    assert y2["Cumulative NRR %"] == pytest.approx(total / 78_600)


def test_payback_and_ltv(terms, costs, cohort):
    r = simulate_cohort_nrr(terms, costs, cohort)
    gp = r.table["Gross Profit"].tolist()
    assert gp[0] < 80_000 <= gp[0] + gp[1]
    assert r.cac_payback_months == pytest.approx(12 + (80_000 - gp[0]) / (gp[1] / 12))
    assert r.ltv_to_cac == pytest.approx(sum(gp) / 80_000)
    assert r.year3_nrr == pytest.approx(r.table["Total ARR"].iloc[2] / r.table["Total ARR"].iloc[0])


# ---------------------------------------------------------------- model routing


def test_small_model_routing_blends_cost(costs):
    routed = costs.model_copy(
        update={"small_model_route_pct": 0.25, "small_input_cost_per_unit": 0.1, "small_output_cost_per_unit": 0.5}
    )
    # Small: 0.8 x 0.10 x 0.625 + 0.2 x 0.50 = 0.05 + 0.10 = 0.15. Blend: 0.75 x 0.90 + 0.25 x 0.15 = 0.7125
    assert routed.small_model_cost_per_unit == pytest.approx(0.15)
    assert routed.blended_cost_per_unit == pytest.approx(0.7125)
    assert costs.blended_cost_per_unit == pytest.approx(0.90)  # zero routing leaves cost unchanged
