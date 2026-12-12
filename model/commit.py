"""Prepaid commit versus pay-as-you-go: credit drawdown, breakage and true-up.

The customer prepays an annual dollar commitment that buys usage at a
discounted commit rate. Usage draws the balance down monthly. Once the balance
is exhausted, further usage is billed as true-up. Credits left at a contract
year end roll over up to the rollover share; the rest is breakage, which the
vendor recognizes as revenue with no serving cost. All credits expire at term end.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

MONTHS_PER_YEAR = 12


class CommitTerms(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    annual_commit: float = Field(..., gt=0, description="Prepaid dollars per contract year.")
    list_rate_per_unit: float = Field(..., gt=0, description="Pay-as-you-go price per unit.")
    commit_discount_pct: float = Field(0.0, ge=0.0, le=0.60)
    starting_monthly_units: float = Field(..., ge=0)
    monthly_usage_growth_pct: float = Field(0.0, ge=-0.20, le=0.30)
    term_months: Literal[12, 24, 36] = 12
    true_up_rate: Literal["commit", "list"] = "list"
    rollover_pct: float = Field(0.0, ge=0.0, le=1.0)

    @property
    def commit_rate(self) -> float:
        return self.list_rate_per_unit * (1 - self.commit_discount_pct)

    @property
    def true_up_rate_per_unit(self) -> float:
        return self.commit_rate if self.true_up_rate == "commit" else self.list_rate_per_unit


@dataclass(frozen=True)
class CommitResult:
    monthly: pd.DataFrame
    total_units: float
    total_commit: float
    consumed: float
    breakage: float
    true_up: float
    unit_cost: float
    payg_revenue: float

    @property
    def billed(self) -> float:
        """Cash billed to the customer: prepaid commit plus true-up."""
        return self.total_commit + self.true_up

    @property
    def utilization_pct(self) -> float:
        return self.consumed / self.total_commit if self.total_commit else 0.0

    @property
    def breakage_pct_of_billed(self) -> float:
        return self.breakage / self.billed if self.billed else 0.0

    @property
    def effective_rate(self) -> float:
        return self.billed / self.total_units if self.total_units else 0.0

    @property
    def customer_savings_pct(self) -> float:
        """Positive when the commit costs the customer less than pay-as-you-go."""
        return 1 - self.billed / self.payg_revenue if self.payg_revenue else 0.0

    @property
    def cogs(self) -> float:
        return self.total_units * self.unit_cost

    @property
    def commit_gm_pct(self) -> float:
        return (self.billed - self.cogs) / self.billed if self.billed else 0.0

    @property
    def payg_gm_pct(self) -> float:
        return (self.payg_revenue - self.cogs) / self.payg_revenue if self.payg_revenue else 0.0


def simulate_commit_drawdown(terms: CommitTerms, unit_cost: float) -> CommitResult:
    """Month-by-month drawdown. Deterministic; dollars throughout except unit columns."""
    rows = []
    balance = 0.0
    consumed = breakage = true_up = 0.0
    total_units = 0.0
    for m in range(terms.term_months):
        if m % MONTHS_PER_YEAR == 0:
            balance += terms.annual_commit
        units = terms.starting_monthly_units * (1 + terms.monthly_usage_growth_pct) ** m
        cost_at_commit = units * terms.commit_rate
        drawn = min(balance, cost_at_commit)
        balance -= drawn
        uncovered_units = (cost_at_commit - drawn) / terms.commit_rate
        month_true_up = uncovered_units * terms.true_up_rate_per_unit
        consumed += drawn
        true_up += month_true_up
        total_units += units

        month_breakage = 0.0
        is_year_end = (m + 1) % MONTHS_PER_YEAR == 0
        if is_year_end:
            last = m + 1 == terms.term_months
            keep = 0.0 if last else balance * terms.rollover_pct
            month_breakage = balance - keep
            breakage += month_breakage
            balance = keep
        rows.append(
            {
                "Month": m + 1,
                "Usage Units": units,
                "Credits Drawn": drawn,
                "True-Up Billed": month_true_up,
                "Breakage": month_breakage,
                "Credit Balance": balance,
            }
        )
    years = terms.term_months // MONTHS_PER_YEAR
    return CommitResult(
        monthly=pd.DataFrame(rows).set_index("Month"),
        total_units=total_units,
        total_commit=terms.annual_commit * years,
        consumed=consumed,
        breakage=breakage,
        true_up=true_up,
        unit_cost=unit_cost,
        payg_revenue=total_units * terms.list_rate_per_unit,
    )
