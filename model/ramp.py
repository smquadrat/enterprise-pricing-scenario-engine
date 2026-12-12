"""Ramped multi-year deals with list-price uplift and optional price lock.

A ramp commits the customer to a seat count that steps up each contract year.
Usage per seat is held constant, so usage ramps with seats. Without a price
lock, the contract rate follows list price uplift each year; with a lock, the
year-1 rates hold for the full term, which is the concession a deal desk
trades for the longer commitment.
"""

from __future__ import annotations

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.economics import CostInputs, compute_unit_economics
from model.tiers import DealTerms, price_deal

MONTHS_PER_YEAR = 12


class RampTerms(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    seat_ramp_pct: list[float] = Field(..., min_length=2, max_length=3)
    list_price_uplift_pct: float = Field(0.0, ge=0.0, le=0.25)
    price_lock: bool = True

    @model_validator(mode="after")
    def _valid_ramp(self) -> RampTerms:
        if any(not 0 < r <= 1 for r in self.seat_ramp_pct):
            raise ValueError("Ramp steps must be in (0, 1].")
        if any(b < a for a, b in zip(self.seat_ramp_pct, self.seat_ramp_pct[1:])):
            raise ValueError("Ramp steps must not decrease.")
        if abs(self.seat_ramp_pct[-1] - 1.0) > 1e-9:
            raise ValueError("Final ramp step must be 100% of committed seats.")
        return self

    @property
    def term_months(self) -> int:
        return len(self.seat_ramp_pct) * MONTHS_PER_YEAR


def _year_terms(
    terms: DealTerms, ramp: RampTerms, year: int, list_factor: float, rate_factor: float
) -> tuple[DealTerms, DealTerms]:
    """(terms at contract rates, terms at current list with no discount) for a contract year."""
    step = ramp.seat_ramp_pct[year]
    seats = max(1, round(terms.committed_seats * step)) if terms.committed_seats else 0
    seat_share = seats / terms.committed_seats if terms.committed_seats else step
    base = {
        "committed_seats": seats,
        "actual_monthly_units": terms.actual_monthly_units * seat_share,
        "contract_term_months": ramp.term_months,
        "included_units_basis": terms.included_units_basis if seats else "pooled",
    }

    def scaled(f: float) -> dict[str, float]:
        return {
            "base_platform_fee_monthly": terms.base_platform_fee_monthly * f,
            "list_seat_price_monthly": terms.list_seat_price_monthly * f,
            "enterprise_addon_monthly": terms.enterprise_addon_monthly * f,
            "overage_unit_price": terms.overage_unit_price * f,
        }

    # Usage-commit deals have no seats; the commit itself ramps instead.
    fee_step = 1.0 if terms.committed_seats else step
    contract_rates = scaled(rate_factor)
    list_rates = scaled(list_factor)
    contract_rates["base_platform_fee_monthly"] *= fee_step
    list_rates["base_platform_fee_monthly"] *= fee_step
    contract = DealTerms.model_validate({**terms.model_dump(), **base, **contract_rates})
    at_list = DealTerms.model_validate({**terms.model_dump(), **base, **list_rates, "contract_discount_pct": 0.0})
    return contract, at_list


def build_ramp_schedule(terms: DealTerms, costs: CostInputs, ramp: RampTerms) -> pd.DataFrame:
    """Contract-year table: seats, list ACV, net ACV, effective discount, gross margin."""
    rows = []
    for y in range(len(ramp.seat_ramp_pct)):
        list_factor = (1 + ramp.list_price_uplift_pct) ** y
        rate_factor = 1.0 if ramp.price_lock else list_factor
        contract, at_list = _year_terms(terms, ramp, y, list_factor, rate_factor)
        econ = compute_unit_economics(contract, costs)
        list_acv = price_deal(at_list).list_acv
        rows.append(
            {
                "Contract Year": f"Year {y + 1}",
                "Seats": contract.committed_seats,
                "Monthly Units": contract.actual_monthly_units,
                "List ACV": list_acv,
                "Net ACV": econ.net_acv,
                "Effective Discount %": 1 - econ.net_acv / list_acv if list_acv else 0.0,
                "Gross Margin %": econ.gross_margin_pct,
            }
        )
    return pd.DataFrame(rows).set_index("Contract Year")


def ramp_summary(schedule: pd.DataFrame) -> dict[str, float]:
    tcv = float(schedule["Net ACV"].sum())
    list_tcv = float(schedule["List ACV"].sum())
    return {
        "TCV": tcv,
        "List TCV": list_tcv,
        "Effective Discount %": 1 - tcv / list_tcv if list_tcv else 0.0,
        "Average ACV": tcv / len(schedule),
    }
