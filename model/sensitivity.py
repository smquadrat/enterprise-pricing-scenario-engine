"""Two-way sensitivity grids for heatmaps and the usage-compression curve.

Each function returns pandas DataFrames indexed by the row driver with the
column driver as columns. Grids are fixed, so output is deterministic.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from model.economics import CostInputs, compute_unit_economics, max_discount_for_gm
from model.tiers import DealTerms

DISCOUNT_GRID = np.round(np.arange(0.0, 0.401, 0.05), 4)
USAGE_MULTIPLIER_GRID = np.array([0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0])
CACHE_HIT_GRID = np.round(np.arange(0.0, 0.901, 0.10), 4)
OVERAGE_MULTIPLIER_GRID = np.array([0.50, 0.75, 1.00, 1.25, 1.50, 1.75, 2.00, 2.50, 3.00])


def _scale_usage(terms: DealTerms, multiplier: float) -> DealTerms:
    return terms.model_copy(update={"actual_monthly_units": terms.actual_monthly_units * multiplier})


def discount_usage_matrix(
    terms: DealTerms,
    costs: CostInputs,
    discounts: np.ndarray = DISCOUNT_GRID,
    usage_multipliers: np.ndarray = USAGE_MULTIPLIER_GRID,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Matrix A. Rows: usage multiplier. Columns: contract discount.

    Returns (gross margin %, net ACV).
    """
    gm = np.zeros((len(usage_multipliers), len(discounts)))
    acv = np.zeros_like(gm)
    for i, m in enumerate(usage_multipliers):
        scaled = _scale_usage(terms, float(m))
        for j, d in enumerate(discounts):
            e = compute_unit_economics(scaled.model_copy(update={"contract_discount_pct": float(d)}), costs)
            gm[i, j] = e.gross_margin_pct
            acv[i, j] = e.net_acv
    idx = pd.Index(usage_multipliers, name="Usage Multiplier")
    cols = pd.Index(discounts, name="Contract Discount %")
    return pd.DataFrame(gm, index=idx, columns=cols), pd.DataFrame(acv, index=idx, columns=cols)


def cache_overage_matrix(
    terms: DealTerms,
    costs: CostInputs,
    cache_hit_rates: np.ndarray = CACHE_HIT_GRID,
    overage_multipliers: np.ndarray = OVERAGE_MULTIPLIER_GRID,
) -> pd.DataFrame:
    """Matrix B. Rows: list overage rate ($ per unit). Columns: prompt cache hit rate.

    Overage rate is varied by scaling the overage multiplier, so rates track the
    deal's own commit price.
    """
    gm = np.zeros((len(overage_multipliers), len(cache_hit_rates)))
    for i, om in enumerate(overage_multipliers):
        t = terms.model_copy(update={"overage_multiplier": float(om)})
        for j, h in enumerate(cache_hit_rates):
            c = costs.model_copy(update={"prompt_cache_hit_rate": float(h)})
            gm[i, j] = compute_unit_economics(t, c).gross_margin_pct
    rates = np.round(terms.overage_unit_price * overage_multipliers, 4)
    return pd.DataFrame(
        gm,
        index=pd.Index(rates, name="Overage Rate"),
        columns=pd.Index(cache_hit_rates, name="Prompt Cache Hit Rate"),
    )


def breakeven_discount_table(
    terms: DealTerms,
    costs: CostInputs,
    target_gm: float = 0.75,
    floor_gm: float = 0.65,
    usage_multipliers: np.ndarray = USAGE_MULTIPLIER_GRID,
) -> pd.DataFrame:
    """Maximum contract discount that clears target and floor GM at each usage level."""
    rows = []
    for m in usage_multipliers:
        scaled = _scale_usage(terms, float(m))
        e = compute_unit_economics(scaled, costs)
        rows.append(
            {
                "Usage Multiplier": float(m),
                "Monthly Units": scaled.actual_monthly_units,
                "GM at Current Discount": e.gross_margin_pct,
                "Max Discount at Target": max_discount_for_gm(scaled, costs, target_gm),
                "Max Discount at Floor": max_discount_for_gm(scaled, costs, floor_gm),
            }
        )
    return pd.DataFrame(rows)


def margin_compression_curve(
    terms: DealTerms,
    costs: CostInputs,
    usage_multipliers: np.ndarray = USAGE_MULTIPLIER_GRID,
) -> pd.DataFrame:
    """Gross margin as usage scales, with and without overage protection.

    The seat-only case zeroes the overage price: revenue stays flat while
    inference cost grows linearly with usage.
    """
    seat_only = terms.model_copy(update={"overage_unit_price": 0.0})
    rows = []
    for m in usage_multipliers:
        rows.append(
            {
                "Usage Multiplier": float(m),
                "With Overage Pricing": compute_unit_economics(_scale_usage(terms, float(m)), costs).gross_margin_pct,
                "Seat Only (No Overage)": compute_unit_economics(_scale_usage(seat_only, float(m)), costs).gross_margin_pct,
            }
        )
    return pd.DataFrame(rows)
