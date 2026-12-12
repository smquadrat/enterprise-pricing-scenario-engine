"""Prepaid commitments and multi-year ramps.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from model import (
    CommitTerms,
    RampTerms,
    build_ramp_schedule,
    compute_unit_economics,
    ramp_summary,
    simulate_commit_drawdown,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- prepaid commit


def _commit(**kw):
    base = dict(annual_commit=1_200, list_rate_per_unit=10.0, commit_discount_pct=0.0, starting_monthly_units=5)
    return CommitTerms(**{**base, **kw})


def test_commit_breakage_when_underused():
    r = simulate_commit_drawdown(_commit(), unit_cost=2.0)
    # 120 credits bought, 60 used: $600 consumed, $600 breakage, no true-up
    assert r.consumed == pytest.approx(600)
    assert r.breakage == pytest.approx(600)
    assert r.true_up == 0
    assert r.utilization_pct == pytest.approx(0.5)
    assert r.commit_gm_pct == pytest.approx((1_200 - 120) / 1_200)


def test_commit_rollover_defers_breakage_to_term_end():
    r = simulate_commit_drawdown(_commit(term_months=24, rollover_pct=0.5), unit_cost=2.0)
    # Year 1: $600 unused, $300 breaks, $300 rolls. Year 2: $1,500 available, $600 used, $900 breaks.
    assert r.monthly.loc[12, "Breakage"] == pytest.approx(300)
    assert r.monthly.loc[24, "Breakage"] == pytest.approx(900)
    assert r.breakage == pytest.approx(1_200)


@pytest.mark.parametrize("basis, expected", [("list", 300.0), ("commit", 240.0)])
def test_commit_true_up_rate(basis, expected):
    # Commit rate $8 buys 150 units; 180 used; 30 units billed as true-up.
    r = simulate_commit_drawdown(_commit(commit_discount_pct=0.2, starting_monthly_units=15, true_up_rate=basis), unit_cost=2.0)
    assert r.true_up == pytest.approx(expected)
    assert r.breakage == pytest.approx(0)
    assert r.payg_revenue == pytest.approx(1_800)
    assert r.customer_savings_pct == pytest.approx(1 - (1_200 + expected) / 1_800)


# ---------------------------------------------------------------- ramp


def test_ramp_steps_seats_and_price_lock(terms, costs):
    ramp = RampTerms(seat_ramp_pct=[0.5, 1.0], list_price_uplift_pct=0.10, price_lock=True)
    sched = build_ramp_schedule(terms, costs, ramp)
    assert list(sched["Seats"]) == [50, 100]
    no_lock = build_ramp_schedule(terms, costs, ramp.model_copy(update={"price_lock": False}))
    assert sched["List ACV"].equals(no_lock["List ACV"])
    assert sched["Net ACV"].iloc[1] < no_lock["Net ACV"].iloc[1]  # the lock gives up the uplift
    assert sched["Net ACV"].iloc[0] == pytest.approx(no_lock["Net ACV"].iloc[0])
    # Final year, no uplift and no lock: matches the base deal on a 24-month term
    flat = build_ramp_schedule(terms, costs, RampTerms(seat_ramp_pct=[0.5, 1.0]))
    base24 = compute_unit_economics(terms.model_copy(update={"contract_term_months": 24}), costs)
    assert flat["Net ACV"].iloc[1] == pytest.approx(base24.net_acv)
    assert flat["Gross Margin %"].iloc[1] == pytest.approx(base24.gross_margin_pct)
    assert ramp_summary(flat)["TCV"] == pytest.approx(flat["Net ACV"].sum())


def test_ramp_validation():
    with pytest.raises(ValidationError):
        RampTerms(seat_ramp_pct=[0.8, 0.6, 1.0])
    with pytest.raises(ValidationError):
        RampTerms(seat_ramp_pct=[0.5, 0.9])
