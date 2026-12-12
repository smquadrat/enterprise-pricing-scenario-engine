"""Packaging tiers and public list-price benchmarks.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from model import (
    Tier,
    gm_at_full_pool,
    usage_boundary,
)
from model.benchmarks import load_benchmarks, model_api_table

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- packaging and benchmarks


def test_usage_boundary_and_full_pool_margin(costs):
    # $40 net, 5% support, 75% target, $0.90 unit cost: 40 x 0.20 / 0.90 = 8.889 units
    assert usage_boundary(40.0, costs, 0.75) == pytest.approx(40 * 0.20 / 0.90)
    tier = Tier(name="Business", monthly_price=50, included_units=8.889, fence="SSO")
    gm = gm_at_full_pool(tier, costs, discount=0.20)
    assert gm == pytest.approx(0.75, abs=1e-4)
    usage_only = Tier(name="PAYG", monthly_price=0, overage_rate=4.5, fence="No commit")
    assert gm_at_full_pool(usage_only, costs) == pytest.approx(1 - 0.05 - 0.90 / 4.5)


def test_benchmark_blend_uses_provider_cache_multiplier(costs):
    b = load_benchmarks(ROOT / "data" / "benchmarks.json")
    table = model_api_table(b, costs).set_index("Model")
    # Sonnet 5.5: 0.8 x 2.00 x (1 - 0.5 x 0.95) + 0.2 x 10.00 = 0.84 + 2.00
    assert table.loc["Claude Sonnet 5.5", "Blended $/M at Deal Mix"] == pytest.approx(2.84)
    assert all(src.startswith("https://") for src in table["Source"])
