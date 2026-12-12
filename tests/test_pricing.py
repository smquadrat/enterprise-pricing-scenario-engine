"""Input validation and the pricing build.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from model import (
    CostInputs,
    DealTerms,
    GuardrailPolicy,
    price_deal,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- validation


def test_discount_above_sixty_percent_rejected(terms):
    with pytest.raises(ValidationError):
        DealTerms.model_validate({**terms.model_dump(), "contract_discount_pct": 0.61})


def test_term_must_be_12_24_or_36(terms):
    with pytest.raises(ValidationError):
        DealTerms.model_validate({**terms.model_dump(), "contract_term_months": 18})


def test_token_shares_must_sum_to_one():
    with pytest.raises(ValidationError):
        CostInputs(input_token_share=0.85, output_token_share=0.20, input_cost_per_unit=1, output_cost_per_unit=1)


def test_cache_hit_rate_capped_at_ninety_percent():
    with pytest.raises(ValidationError):
        CostInputs(input_cost_per_unit=1, output_cost_per_unit=1, prompt_cache_hit_rate=0.95)


def test_deal_without_committed_revenue_rejected():
    with pytest.raises(ValidationError):
        DealTerms(actual_monthly_units=100, overage_unit_price=1.0)


def test_policy_floor_cannot_exceed_target():
    with pytest.raises(ValidationError):
        GuardrailPolicy(target_gm_pct=0.70, floor_gm_pct=0.75)


# ---------------------------------------------------------------- pricing


def test_acv_breakdown(terms):
    p = price_deal(terms)
    # List: (1,000 + 5,000 + 500 + 500 x 2.50) x 12 = 7,750 x 12 = 93,000
    assert p.list_acv == pytest.approx(93_000)
    # Discount: 6,000 x 20% x 12 = 14,400 (overage and add-ons undiscounted)
    assert p.discount_annual == pytest.approx(14_400)
    assert p.net_base_seat_arr == pytest.approx(57_600)
    assert p.overage_arr == pytest.approx(15_000)
    assert p.addon_arr == pytest.approx(6_000)
    assert p.net_acv == pytest.approx(78_600)
    assert p.blended_discount_pct == pytest.approx(14_400 / 93_000)


def test_discount_on_overage_and_per_seat_pool(terms):
    t = DealTerms.model_validate(
        {
            **terms.model_dump(),
            "included_units_basis": "per_seat",
            "included_monthly_units": 12,  # 12 x 100 seats = 1,200 pool -> 300 overage
            "discount_applies_to_overage": True,
        }
    )
    p = price_deal(t)
    assert t.total_included_units == 1_200
    # 300 x 2.50 x 0.80 x 12 = 7,200
    assert p.overage_arr == pytest.approx(7_200)
    # Discount: 14,400 base + 300 x 2.50 x 0.20 x 12 = 1,800
    assert p.discount_annual == pytest.approx(16_200)
