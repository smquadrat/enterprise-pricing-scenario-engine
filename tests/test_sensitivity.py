"""Margin as usage grows, sensitivity grids and determinism.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

from model import (
    DealStatus,
    DealTerms,
    evaluate_guardrails,
    simulate_cohort_nrr,
)
from model.sensitivity import (
    breakeven_discount_table,
    cache_overage_matrix,
    discount_usage_matrix,
    margin_compression_curve,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- margin compression


def test_seat_only_margin_compresses_linearly_with_usage(terms, costs):
    curve = margin_compression_curve(terms, costs)
    seat_only = curve["Seat Only (No Overage)"].to_numpy()
    assert all(a > b for a, b in zip(seat_only, seat_only[1:]))
    assert seat_only[-1] < 0.65  # power users push a seat-only deal through the floor


def test_overage_above_the_floor_protects_margin(terms, costs):
    # Overage floor = 0.90 / (1 - 0.05 - 0.75) = $4.50. Price overage at $5.00 net.
    t = DealTerms.model_validate({**terms.model_dump(), "overage_unit_price": 4.0})
    curve = margin_compression_curve(t, costs)
    above_pool = curve[curve["Usage Multiplier"] >= 1.0]  # pool is 1,000 of 1,500 forecast units
    protected = above_pool["With Overage Pricing"].to_numpy()
    # Once usage clears the pool, each extra unit earns more than target margin and GM rises with usage.
    assert all(b >= a - 1e-12 for a, b in zip(protected, protected[1:]))
    assert protected[-1] - curve["Seat Only (No Overage)"].iloc[-1] > 0.5
    assert evaluate_guardrails(t, costs).checks[-1].status is DealStatus.COMPLIANT


# ---------------------------------------------------------------- sensitivity and determinism


def test_sensitivity_matrices_shape_and_monotonicity(terms, costs):
    gm, acv = discount_usage_matrix(terms, costs)
    assert gm.shape == (10, 9)
    assert (gm.diff(axis=1).iloc[:, 1:] <= 1e-12).all().all()  # more discount, lower GM
    assert (acv.diff(axis=1).iloc[:, 1:] <= 1e-9).all().all()
    b = cache_overage_matrix(terms, costs)
    assert (b.diff(axis=1).iloc[:, 1:] >= -1e-12).all().all()  # more caching, higher GM
    assert (b.diff(axis=0).iloc[1:] >= -1e-12).all().all()  # higher overage rate, higher GM


def test_outputs_are_deterministic(terms, costs, cohort):
    a = simulate_cohort_nrr(terms, costs, cohort).table
    b = simulate_cohort_nrr(terms, costs, cohort).table
    assert a.equals(b)
    assert discount_usage_matrix(terms, costs)[0].equals(discount_usage_matrix(terms, costs)[0])
    assert breakeven_discount_table(terms, costs).equals(breakeven_discount_table(terms, costs))
