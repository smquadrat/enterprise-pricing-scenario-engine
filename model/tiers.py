"""Deal terms schema and hybrid pricing engine.

A deal is priced as a monthly platform fee plus committed seats, a pool of
included usage units, metered overage above the pool, and enterprise add-ons.
All amounts are in USD. Units are whatever the scenario meters (for example
millions of tokens or agent runs); the engine is unit-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MONTHS_PER_YEAR = 12


class DealTerms(BaseModel):
    """Commercial terms for a single enterprise contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    base_platform_fee_monthly: float = Field(0.0, ge=0)
    committed_seats: int = Field(0, ge=0)
    list_seat_price_monthly: float = Field(0.0, ge=0)

    included_monthly_units: float = Field(0.0, ge=0)
    included_units_basis: Literal["pooled", "per_seat"] = "pooled"
    actual_monthly_units: float = Field(0.0, ge=0)

    overage_unit_price: float = Field(0.0, ge=0)
    overage_multiplier: float = Field(1.0, ge=0.5, le=3.0)

    enterprise_addon_monthly: float = Field(0.0, ge=0)

    contract_discount_pct: float = Field(0.0, ge=0.0, le=0.60)
    discount_applies_to_overage: bool = False
    discount_applies_to_addons: bool = False

    contract_term_months: Literal[12, 24, 36] = 12

    @model_validator(mode="after")
    def _check_revenue_exists(self) -> DealTerms:
        committed = (
            self.base_platform_fee_monthly + self.committed_seats * self.list_seat_price_monthly + self.enterprise_addon_monthly
        )
        if committed <= 0:
            raise ValueError("Deal must carry a platform fee, seats or add-ons.")
        if self.included_units_basis == "per_seat" and self.committed_seats == 0:
            raise ValueError("Per-seat included units require committed_seats > 0.")
        return self

    @property
    def total_included_units(self) -> float:
        if self.included_units_basis == "per_seat":
            return self.included_monthly_units * self.committed_seats
        return self.included_monthly_units

    @property
    def overage_units(self) -> float:
        return max(0.0, self.actual_monthly_units - self.total_included_units)

    @property
    def list_overage_rate(self) -> float:
        """Overage price per unit before contract discount."""
        return self.overage_unit_price * self.overage_multiplier

    @property
    def net_overage_rate(self) -> float:
        if self.discount_applies_to_overage:
            return self.list_overage_rate * (1 - self.contract_discount_pct)
        return self.list_overage_rate


@dataclass(frozen=True)
class PriceBreakdown:
    """Monthly and annual revenue build. Annual figures equal 12x monthly."""

    list_platform_monthly: float
    list_seat_monthly: float
    list_addon_monthly: float
    list_overage_monthly: float
    discount_monthly: float
    net_base_seat_monthly: float
    net_overage_monthly: float
    net_addon_monthly: float

    @property
    def list_monthly(self) -> float:
        return self.list_platform_monthly + self.list_seat_monthly + self.list_addon_monthly + self.list_overage_monthly

    @property
    def net_monthly(self) -> float:
        return self.net_base_seat_monthly + self.net_overage_monthly + self.net_addon_monthly

    @property
    def list_acv(self) -> float:
        return self.list_monthly * MONTHS_PER_YEAR

    @property
    def discount_annual(self) -> float:
        return self.discount_monthly * MONTHS_PER_YEAR

    @property
    def net_base_seat_arr(self) -> float:
        return self.net_base_seat_monthly * MONTHS_PER_YEAR

    @property
    def overage_arr(self) -> float:
        return self.net_overage_monthly * MONTHS_PER_YEAR

    @property
    def addon_arr(self) -> float:
        return self.net_addon_monthly * MONTHS_PER_YEAR

    @property
    def net_acv(self) -> float:
        return self.net_monthly * MONTHS_PER_YEAR

    @property
    def blended_discount_pct(self) -> float:
        return self.discount_annual / self.list_acv if self.list_acv else 0.0

    def as_rows(self) -> list[tuple[str, float, float]]:
        """(line item, monthly, annual) rows for display."""
        items = [
            ("List ACV", self.list_monthly),
            ("Discount", -self.discount_monthly),
            ("Net Base + Seat ARR", self.net_base_seat_monthly),
            ("Overage ARR", self.net_overage_monthly),
            ("Add-on ARR", self.net_addon_monthly),
            ("Total Net ACV", self.net_monthly),
        ]
        return [(name, m, m * MONTHS_PER_YEAR) for name, m in items]


def price_deal(terms: DealTerms) -> PriceBreakdown:
    """Price a deal. Pure function of its inputs."""
    d = terms.contract_discount_pct
    list_platform = terms.base_platform_fee_monthly
    list_seat = terms.committed_seats * terms.list_seat_price_monthly
    list_addon = terms.enterprise_addon_monthly
    list_overage = terms.overage_units * terms.list_overage_rate

    net_base_seat = (list_platform + list_seat) * (1 - d)
    net_overage = terms.overage_units * terms.net_overage_rate
    net_addon = list_addon * (1 - d) if terms.discount_applies_to_addons else list_addon

    discount = (list_platform + list_seat - net_base_seat) + (list_overage - net_overage) + (list_addon - net_addon)
    return PriceBreakdown(
        list_platform_monthly=list_platform,
        list_seat_monthly=list_seat,
        list_addon_monthly=list_addon,
        list_overage_monthly=list_overage,
        discount_monthly=discount,
        net_base_seat_monthly=net_base_seat,
        net_overage_monthly=net_overage,
        net_addon_monthly=net_addon,
    )


def format_currency(value: float, decimals: int = 0) -> str:
    """$142,500 style. Negative values render as -$12,000."""
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.{decimals}f}"


def format_pct(value: float, decimals: int = 1) -> str:
    """0.742 -> 74.2%."""
    return f"{value * 100:.{decimals}f}%"


def format_compact_currency(value: float) -> str:
    """$1.42M / $142.5K style for chart labels."""
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1_000_000:
        return f"{sign}${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"{sign}${v / 1_000:.1f}K"
    return f"{sign}${v:,.0f}"
