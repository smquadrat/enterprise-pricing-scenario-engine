"""Packaging tiers, price fences and the seat-versus-usage boundary.

A tier's included usage is safe only up to the point where the seat (or
contract) price still earns target margin after inference cost. Past that
boundary, usage must be metered. The fence is the feature or limit that keeps
customers from buying the lower tier when they need the higher one.
"""

from __future__ import annotations

import math
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from model.economics import CostInputs


class Tier(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    price_basis: Literal["per_seat", "per_contract"] = "per_seat"
    monthly_price: float = Field(..., ge=0)
    included_units: float = Field(0.0, ge=0, description="Per seat or per contract, matching price_basis.")
    overage_rate: float = Field(0.0, ge=0)
    fence: str
    features: list[str] = Field(default_factory=list)


def usage_boundary(net_price: float, costs: CostInputs, target_gm: float) -> float:
    """Units per seat (or per contract) the price can carry at target gross margin.

    Revenue P, unit cost c, support share s: (P - s P - u c) / P = t  =>  u = P (1 - s - t) / c.
    """
    headroom = 1 - costs.support_and_se_pct_of_acv - target_gm
    c = costs.blended_cost_per_unit
    if c <= 0:
        return math.inf
    return max(0.0, net_price * headroom / c)


def gm_at_full_pool(tier: Tier, costs: CostInputs, discount: float = 0.0) -> float | None:
    """Gross margin when the included pool is fully consumed (seat or contract revenue only).

    For a usage-only tier (no fixed price), margin on metered usage at the overage rate.
    """
    price = tier.monthly_price * (1 - discount)
    c = costs.blended_cost_per_unit
    s = costs.support_and_se_pct_of_acv
    if price > 0:
        return 1 - s - tier.included_units * c / price
    if tier.overage_rate > 0:
        return 1 - s - c / tier.overage_rate
    return None


def packaging_table(tiers: list[Tier], costs: CostInputs, target_gm: float, discount: float = 0.0) -> pd.DataFrame:
    rows = []
    for t in tiers:
        net = t.monthly_price * (1 - discount)
        boundary = usage_boundary(net, costs, target_gm) if net > 0 else 0.0
        gm = gm_at_full_pool(t, costs, discount)
        within = t.included_units <= boundary + 1e-9 if net > 0 else None
        rows.append(
            {
                "Tier": t.name,
                "Basis": "Per seat" if t.price_basis == "per_seat" else "Per contract",
                "Net Price / Month": net,
                "Included Units": t.included_units,
                "Margin-Safe Units": boundary,
                "GM at Full Pool": gm,
                "Pool Within Boundary": within,
                "Overage Rate": t.overage_rate,
                "Fence": t.fence,
                "Features": ", ".join(t.features),
            }
        )
    return pd.DataFrame(rows)
