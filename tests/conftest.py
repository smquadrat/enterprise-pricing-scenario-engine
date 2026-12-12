"""Shared fixtures: one small hybrid deal, its cost inputs and cohort assumptions."""

from __future__ import annotations

from pathlib import Path

import pytest

from model import (
    CohortAssumptions,
    CostInputs,
    DealTerms,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def terms() -> DealTerms:
    # Platform $1,000 + 100 seats x $50 = $6,000 / month committed.
    # Pool 1,000 units; usage 1,500 -> 500 overage units at $2.00 x 1.25 = $2.50.
    return DealTerms(
        base_platform_fee_monthly=1_000,
        committed_seats=100,
        list_seat_price_monthly=50,
        included_monthly_units=1_000,
        actual_monthly_units=1_500,
        overage_unit_price=2.0,
        overage_multiplier=1.25,
        enterprise_addon_monthly=500,
        contract_discount_pct=0.20,
        contract_term_months=12,
    )


@pytest.fixture
def costs() -> CostInputs:
    # Blended unit cost = 0.8 x 1.00 x (1 - 0.5 x 0.75) + 0.2 x 2.00 = 0.5 + 0.4 = $0.90
    return CostInputs(
        input_token_share=0.8,
        output_token_share=0.2,
        input_cost_per_unit=1.0,
        output_cost_per_unit=2.0,
        prompt_cache_hit_rate=0.5,
        cache_discount_pct=0.75,
        fixed_infra_overhead_monthly=200,
        support_and_se_pct_of_acv=0.05,
        onboarding_cost_one_time=6_000,
    )


@pytest.fixture
def cohort() -> CohortAssumptions:
    return CohortAssumptions(
        cac=80_000,
        annual_seat_expansion_pct=0.10,
        annual_usage_growth_pct=0.50,
        annual_logo_churn_pct=0.10,
        annual_price_uplift_pct=0.05,
        inference_cost_deflation_pct=0.20,
    )
