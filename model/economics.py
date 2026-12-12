"""Inference COGS, deal-desk guardrails and 3-year cohort NRR.

In a hybrid AI contract, seat revenue is fixed and discounted while inference
cost scales with usage. Unless overage is priced at or above the overage floor,
gross margin falls as heavy users grow.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.tiers import (
    MONTHS_PER_YEAR,
    DealTerms,
    PriceBreakdown,
    format_currency,
    format_pct,
    price_deal,
)

_EPS = 1e-9


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------


class CostInputs(BaseModel):
    """Serving and delivery cost assumptions for one deal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    input_token_share: float = Field(0.85, ge=0.0, le=1.0)
    output_token_share: float = Field(0.15, ge=0.0, le=1.0)
    input_cost_per_unit: float = Field(..., ge=0)
    output_cost_per_unit: float = Field(..., ge=0)
    prompt_cache_hit_rate: float = Field(0.0, ge=0.0, le=0.90)
    cache_discount_pct: float = Field(0.75, ge=0.0, le=1.0)
    fixed_infra_overhead_monthly: float = Field(0.0, ge=0)
    support_and_se_pct_of_acv: float = Field(0.0, ge=0.0, le=0.30)
    onboarding_cost_one_time: float = Field(0.0, ge=0)
    small_model_route_pct: float = Field(0.0, ge=0.0, le=0.95)
    small_input_cost_per_unit: float = Field(0.0, ge=0)
    small_output_cost_per_unit: float = Field(0.0, ge=0)

    @model_validator(mode="after")
    def _shares_sum_to_one(self) -> CostInputs:
        if abs(self.input_token_share + self.output_token_share - 1.0) > 1e-6:
            raise ValueError("input_token_share and output_token_share must sum to 1.0.")
        return self

    @property
    def _cache_factor(self) -> float:
        return 1 - self.prompt_cache_hit_rate * self.cache_discount_pct

    @property
    def effective_input_cost_per_unit(self) -> float:
        """Frontier-model input cost after cached reads are billed at the cache discount."""
        return self.input_cost_per_unit * self._cache_factor

    @property
    def frontier_cost_per_unit(self) -> float:
        return self.input_token_share * self.effective_input_cost_per_unit + self.output_token_share * self.output_cost_per_unit

    @property
    def small_model_cost_per_unit(self) -> float:
        return (
            self.input_token_share * self.small_input_cost_per_unit * self._cache_factor
            + self.output_token_share * self.small_output_cost_per_unit
        )

    @property
    def blended_cost_per_unit(self) -> float:
        """Cost per unit across the model mix: routed share goes to the small model."""
        r = self.small_model_route_pct
        return (1 - r) * self.frontier_cost_per_unit + r * self.small_model_cost_per_unit


class GuardrailPolicy(BaseModel):
    """Deal-desk approval thresholds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    target_gm_pct: float = Field(0.75, gt=0, lt=1)
    floor_gm_pct: float = Field(0.65, gt=0, lt=1)
    max_standard_discount_pct: float = Field(0.20, ge=0, le=0.60)
    max_exception_discount_pct: float = Field(0.35, ge=0, le=0.60)
    max_payback_months: float = Field(14.0, gt=0)
    blocked_payback_months: float = Field(24.0, gt=0)
    term_discount_bonus_pct: dict[int, float] = Field(
        default_factory=lambda: {12: 0.0, 24: 0.05, 36: 0.10},
        description="Extra discount authority earned by a longer committed term.",
    )

    def standard_discount_limit(self, term_months: int) -> float:
        return self.max_standard_discount_pct + self.term_discount_bonus_pct.get(term_months, 0.0)

    def exception_discount_limit(self, term_months: int) -> float:
        return self.max_exception_discount_pct + self.term_discount_bonus_pct.get(term_months, 0.0)

    @model_validator(mode="after")
    def _ordered(self) -> GuardrailPolicy:
        if self.floor_gm_pct > self.target_gm_pct:
            raise ValueError("floor_gm_pct must not exceed target_gm_pct.")
        if self.max_standard_discount_pct > self.max_exception_discount_pct:
            raise ValueError("Standard discount limit must not exceed exception limit.")
        if self.max_payback_months > self.blocked_payback_months:
            raise ValueError("max_payback_months must not exceed blocked_payback_months.")
        return self


class CohortAssumptions(BaseModel):
    """Post-signature behavior of the account over three years."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    cac: float = Field(..., gt=0)
    annual_seat_expansion_pct: float = Field(0.0, ge=-0.5, le=1.0)
    annual_usage_growth_pct: float = Field(0.0, ge=-0.5, le=3.0)
    annual_logo_churn_pct: float = Field(0.0, ge=0.0, le=0.5)
    annual_price_uplift_pct: float = Field(0.0, ge=0.0, le=0.20)
    inference_cost_deflation_pct: float = Field(0.0, ge=0.0, le=0.80)


# --------------------------------------------------------------------------
# Unit economics
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DealEconomics:
    """Annual steady-state P&L for a deal. Onboarding is amortized over the term."""

    pricing: PriceBreakdown
    inference_cogs: float
    infra_cogs: float
    support_se_cogs: float
    onboarding_amortized: float
    blended_cost_per_unit: float

    @property
    def net_acv(self) -> float:
        return self.pricing.net_acv

    @property
    def total_cogs(self) -> float:
        return self.inference_cogs + self.infra_cogs + self.support_se_cogs + self.onboarding_amortized

    @property
    def gross_profit(self) -> float:
        return self.net_acv - self.total_cogs

    @property
    def gross_margin_pct(self) -> float:
        return self.gross_profit / self.net_acv if self.net_acv else 0.0

    @property
    def volume_cogs(self) -> float:
        """COGS that do not scale with revenue: inference, infra, onboarding."""
        return self.inference_cogs + self.infra_cogs + self.onboarding_amortized

    def pnl_rows(self) -> list[tuple[str, float]]:
        p = self.pricing
        return [
            ("List ACV", p.list_acv),
            ("Contract discount", -p.discount_annual),
            ("Net Base + Seat ARR", p.net_base_seat_arr),
            ("Overage ARR", p.overage_arr),
            ("Add-on ARR", p.addon_arr),
            ("Total Net ACV", p.net_acv),
            ("Inference COGS", -self.inference_cogs),
            ("Fixed infrastructure", -self.infra_cogs),
            ("Support and SE", -self.support_se_cogs),
            ("Onboarding (amortized)", -self.onboarding_amortized),
            ("Gross Profit", self.gross_profit),
        ]


def compute_unit_economics(terms: DealTerms, costs: CostInputs) -> DealEconomics:
    pricing = price_deal(terms)
    unit_cost = costs.blended_cost_per_unit
    return DealEconomics(
        pricing=pricing,
        inference_cogs=terms.actual_monthly_units * unit_cost * MONTHS_PER_YEAR,
        infra_cogs=costs.fixed_infra_overhead_monthly * MONTHS_PER_YEAR,
        support_se_cogs=costs.support_and_se_pct_of_acv * pricing.net_acv,
        onboarding_amortized=costs.onboarding_cost_one_time * MONTHS_PER_YEAR / terms.contract_term_months,
        blended_cost_per_unit=unit_cost,
    )


def required_net_acv(econ: DealEconomics, support_pct: float, target_gm: float) -> float:
    """Net ACV at which gross margin equals target, holding volume COGS fixed.

    GM = 1 - s - V / R  =>  R* = V / (1 - s - target). Infinite if unreachable.
    """
    headroom = 1 - support_pct - target_gm
    if headroom <= 0:
        return math.inf
    return econ.volume_cogs / headroom


def overage_floor(costs: CostInputs, target_gm: float) -> float:
    """Lowest net overage price per unit at which incremental usage earns target GM."""
    headroom = 1 - costs.support_and_se_pct_of_acv - target_gm
    if headroom <= 0:
        return math.inf
    return costs.blended_cost_per_unit / headroom


# --------------------------------------------------------------------------
# Breakeven adjustments
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class BreakevenAdjustments:
    """Single-lever changes that each, on their own, restore target gross margin.

    A value of None means the lever does not apply to this deal or cannot reach
    target alone. revenue_gap is zero when the deal already meets target.
    """

    target_gm_pct: float
    required_net_acv: float
    revenue_gap: float
    max_discount_pct: float | None
    required_list_seat_price: float | None
    required_overage_multiplier: float | None
    required_net_overage_rate: float | None
    max_included_units: float | None
    overage_floor: float


def breakeven_adjustments(terms: DealTerms, costs: CostInputs, target_gm: float = 0.75) -> BreakevenAdjustments:
    econ = compute_unit_economics(terms, costs)
    p = econ.pricing
    r_now = p.net_acv
    r_req = required_net_acv(econ, costs.support_and_se_pct_of_acv, target_gm)
    gap = max(0.0, r_req - r_now)
    d = terms.contract_discount_pct
    feasible = math.isfinite(r_req)

    # Lever 1: maximum contract discount, holding everything else.
    discountable_list = (p.list_platform_monthly + p.list_seat_monthly) * MONTHS_PER_YEAR
    fixed_rev = 0.0
    if terms.discount_applies_to_overage:
        discountable_list += p.list_overage_monthly * MONTHS_PER_YEAR
    else:
        fixed_rev += p.overage_arr
    if terms.discount_applies_to_addons:
        discountable_list += p.list_addon_monthly * MONTHS_PER_YEAR
    else:
        fixed_rev += p.addon_arr
    max_disc: float | None = None
    if feasible and discountable_list > 0:
        d_star = 1 - (r_req - fixed_rev) / discountable_list
        max_disc = d_star if d_star >= 0 else None
        if max_disc is not None:
            max_disc = min(max_disc, 1.0)

    # Lever 2: list seat price at the current discount.
    seat_price: float | None = None
    if feasible and terms.committed_seats > 0 and d < 1:
        seat_net_needed = r_req - (r_now - p.list_seat_monthly * (1 - d) * MONTHS_PER_YEAR)
        if seat_net_needed > 0:
            seat_price = seat_net_needed / (terms.committed_seats * MONTHS_PER_YEAR * (1 - d))
        else:
            seat_price = 0.0

    # Lever 3: overage rate on current overage volume.
    mult: float | None = None
    net_rate: float | None = None
    if feasible and terms.overage_units > 0:
        overage_needed = r_req - (r_now - p.overage_arr)
        net_rate = max(0.0, overage_needed / (terms.overage_units * MONTHS_PER_YEAR))
        disc_factor = (1 - d) if terms.discount_applies_to_overage else 1.0
        if terms.overage_unit_price > 0 and disc_factor > 0:
            mult = net_rate / (terms.overage_unit_price * disc_factor)

    # Lever 4: shrink the included pool so more usage bills as overage.
    max_included: float | None = None
    if feasible and terms.net_overage_rate > 0:
        overage_needed = r_req - (r_now - p.overage_arr)
        units_needed = max(0.0, overage_needed / (terms.net_overage_rate * MONTHS_PER_YEAR))
        pool = terms.actual_monthly_units - units_needed
        if pool >= 0:
            pool = min(pool, terms.total_included_units) if gap > 0 else terms.total_included_units
            if terms.included_units_basis == "per_seat":
                pool = pool / terms.committed_seats
            max_included = pool

    return BreakevenAdjustments(
        target_gm_pct=target_gm,
        required_net_acv=r_req,
        revenue_gap=gap,
        max_discount_pct=max_disc,
        required_list_seat_price=seat_price,
        required_overage_multiplier=mult,
        required_net_overage_rate=net_rate,
        max_included_units=max_included,
        overage_floor=overage_floor(costs, target_gm),
    )


def max_discount_for_gm(terms: DealTerms, costs: CostInputs, gm: float) -> float | None:
    """Highest contract discount (0 to 60%) that still clears a gross margin level."""
    adj = breakeven_adjustments(terms, costs, gm)
    if adj.max_discount_pct is None:
        return None
    return min(adj.max_discount_pct, 0.60)


# --------------------------------------------------------------------------
# 3-year cohort NRR
# --------------------------------------------------------------------------

COHORT_YEARS = 3


@dataclass(frozen=True)
class CohortResult:
    table: pd.DataFrame
    cac: float
    cac_payback_months: float
    ltv_to_cac: float
    year3_nrr: float


def _payback_months(cac: float, annual_gp: list[float]) -> float:
    """Months until cumulative gross profit covers CAC.

    Within the modeled years, gross profit accrues evenly by month. Past year
    three, the year-three monthly run rate is extended. Returns inf if gross
    profit never covers CAC.
    """
    cumulative = 0.0
    for i, gp in enumerate(annual_gp):
        monthly = gp / MONTHS_PER_YEAR
        if monthly > 0 and cumulative + gp >= cac - _EPS:
            return i * MONTHS_PER_YEAR + (cac - cumulative) / monthly
        cumulative += gp
    tail = annual_gp[-1] / MONTHS_PER_YEAR
    if tail <= 0:
        return math.inf
    return len(annual_gp) * MONTHS_PER_YEAR + (cac - cumulative) / tail


def simulate_cohort_nrr(terms: DealTerms, costs: CostInputs, cohort: CohortAssumptions) -> CohortResult:
    """Expected-value 3-year projection for one signed account.

    Logo churn enters as survival probability. Year 1 reproduces the deal-desk
    P&L exactly. Seat expansion is priced at the original discount; price
    uplift applies to all recurring components and to the overage rate.
    """
    base = price_deal(terms)
    unit_cost = costs.blended_cost_per_unit
    term_years = terms.contract_term_months / MONTHS_PER_YEAR
    rows = []
    cum_gp = 0.0
    year1_total = None
    for k in range(COHORT_YEARS):
        survival = (1 - cohort.annual_logo_churn_pct) ** k
        uplift = (1 + cohort.annual_price_uplift_pct) ** k
        seat_factor = (1 + cohort.annual_seat_expansion_pct) ** k

        retained = survival * uplift * (base.net_base_seat_arr + base.addon_arr)
        expansion_seats = (
            survival
            * uplift
            * terms.committed_seats
            * (seat_factor - 1)
            * terms.list_seat_price_monthly
            * (1 - terms.contract_discount_pct)
            * MONTHS_PER_YEAR
        )
        usage = terms.actual_monthly_units * (1 + cohort.annual_usage_growth_pct) ** k
        if terms.included_units_basis == "per_seat":
            included = terms.total_included_units * seat_factor
        else:
            included = terms.total_included_units
        overage_units = max(0.0, usage - included)
        overage_arr = survival * uplift * overage_units * terms.net_overage_rate * MONTHS_PER_YEAR
        expansion_usage = expansion_seats + overage_arr
        total = retained + expansion_usage

        inference = survival * usage * unit_cost * (1 - cohort.inference_cost_deflation_pct) ** k * MONTHS_PER_YEAR
        infra = survival * costs.fixed_infra_overhead_monthly * MONTHS_PER_YEAR
        support = costs.support_and_se_pct_of_acv * total
        onboarding = costs.onboarding_cost_one_time / term_years if k < term_years else 0.0
        cogs = inference + infra + support + onboarding
        gp = total - cogs
        cum_gp += gp
        if year1_total is None:
            year1_total = total
        rows.append(
            {
                "Year": f"Year {k + 1}",
                "Retained Seat ARR": retained,
                "Expansion & Usage ARR": expansion_usage,
                "Total ARR": total,
                "COGS": cogs,
                "Gross Profit": gp,
                "Gross Margin %": gp / total if total else 0.0,
                "Cumulative NRR %": total / year1_total if year1_total else 0.0,
                "Cumulative Gross Profit": cum_gp,
                "LTV:CAC (Cumulative)": cum_gp / cohort.cac,
            }
        )

    table = pd.DataFrame(rows).set_index("Year")
    payback = _payback_months(cohort.cac, table["Gross Profit"].tolist())
    # Show payback only in the year CAC is recovered.
    recovered_by = [
        payback if i * MONTHS_PER_YEAR < payback <= (i + 1) * MONTHS_PER_YEAR else math.nan for i in range(COHORT_YEARS)
    ]
    table.insert(list(table.columns).index("Cumulative Gross Profit"), "CAC Payback (Months)", recovered_by)
    return CohortResult(
        table=table,
        cac=cohort.cac,
        cac_payback_months=payback,
        ltv_to_cac=float(table["LTV:CAC (Cumulative)"].iloc[-1]),
        year3_nrr=float(table["Cumulative NRR %"].iloc[-1]),
    )


# --------------------------------------------------------------------------
# Guardrails
# --------------------------------------------------------------------------


class DealStatus(StrEnum):
    COMPLIANT = "COMPLIANT"
    REVIEW = "REVIEW"
    BLOCKED = "BLOCKED"

    @property
    def rank(self) -> int:
        return {"COMPLIANT": 0, "REVIEW": 1, "BLOCKED": 2}[self.value]

    @property
    def approver(self) -> str:
        return {
            "COMPLIANT": "Auto-Approve (AE)",
            "REVIEW": "Deal Desk / Strategy & Ops Sign-Off",
            "BLOCKED": "VP Finance / CCO Escalation",
        }[self.value]


@dataclass(frozen=True)
class RuleCheck:
    code: str
    rule: str
    status: DealStatus
    citation: str


@dataclass(frozen=True)
class GuardrailResult:
    status: DealStatus
    checks: list[RuleCheck]
    economics: DealEconomics
    adjustments: BreakevenAdjustments
    cac_payback_months: float | None
    policy: GuardrailPolicy = field(default_factory=GuardrailPolicy)

    @property
    def approver(self) -> str:
        return self.status.approver

    @property
    def triggered(self) -> list[RuleCheck]:
        return [c for c in self.checks if c.status is not DealStatus.COMPLIANT]


def _fmt_months(m: float | None) -> str:
    if m is None:
        return "n/a"
    if math.isinf(m):
        return "not recovered"
    return f"{m:.1f} months"


def evaluate_guardrails(
    terms: DealTerms,
    costs: CostInputs,
    policy: GuardrailPolicy | None = None,
    cohort: CohortAssumptions | None = None,
) -> GuardrailResult:
    """Apply deal-desk policy. Overall status is the most severe rule outcome.

    Boundaries are inclusive in the deal's favor: a GM exactly at target, a
    discount exactly at the standard limit, or payback exactly at the maximum
    is compliant.
    """
    policy = policy or GuardrailPolicy()
    econ = compute_unit_economics(terms, costs)
    adj = breakeven_adjustments(terms, costs, policy.target_gm_pct)
    checks: list[RuleCheck] = []

    gm = econ.gross_margin_pct
    if gm >= policy.target_gm_pct - _EPS:
        s, msg = DealStatus.COMPLIANT, f"Gross margin {format_pct(gm)} meets the {format_pct(policy.target_gm_pct)} target."
    elif gm >= policy.floor_gm_pct - _EPS:
        s, msg = (
            DealStatus.REVIEW,
            (
                f"Gross margin {format_pct(gm)} is below the {format_pct(policy.target_gm_pct)} target "
                f"and at or above the {format_pct(policy.floor_gm_pct)} floor."
            ),
        )
    else:
        s, msg = DealStatus.BLOCKED, f"Gross margin {format_pct(gm)} is below the {format_pct(policy.floor_gm_pct)} floor."
    checks.append(RuleCheck("GM-01", "Gross margin vs. target and floor", s, msg))

    disc = terms.contract_discount_pct
    term = terms.contract_term_months
    std_limit = policy.standard_discount_limit(term)
    exc_limit = policy.exception_discount_limit(term)
    if disc <= std_limit + _EPS:
        s, msg = (
            DealStatus.COMPLIANT,
            (
                f"Contract discount {format_pct(disc)} is within the {format_pct(std_limit)} "
                f"standard limit for a {term}-month term."
            ),
        )
    elif disc <= exc_limit + _EPS:
        s, msg = (
            DealStatus.REVIEW,
            (f"Contract discount {format_pct(disc)} exceeds the {format_pct(std_limit)} standard limit for a {term}-month term."),
        )
    else:
        s, msg = (
            DealStatus.BLOCKED,
            (
                f"Contract discount {format_pct(disc)} exceeds the {format_pct(exc_limit)} "
                f"exception limit for a {term}-month term."
            ),
        )
    checks.append(RuleCheck("DSC-01", "Contract discount authority", s, msg))

    payback: float | None = None
    if cohort is not None:
        payback = simulate_cohort_nrr(terms, costs, cohort).cac_payback_months
        if payback <= policy.max_payback_months + _EPS:
            s, msg = DealStatus.COMPLIANT, f"CAC payback {_fmt_months(payback)} is within {policy.max_payback_months:.0f} months."
        elif payback <= policy.blocked_payback_months + _EPS:
            s, msg = (
                DealStatus.REVIEW,
                f"CAC payback {_fmt_months(payback)} exceeds the {policy.max_payback_months:.0f}-month limit.",
            )
        else:
            s, msg = DealStatus.BLOCKED, f"CAC payback {_fmt_months(payback)} exceeds {policy.blocked_payback_months:.0f} months."
        checks.append(RuleCheck("PAY-01", "CAC payback", s, msg))

    floor_rate = adj.overage_floor
    if terms.overage_units <= 0:
        s, msg = DealStatus.COMPLIANT, "Usage is within the included pool; no overage exposure at current volume."
    elif terms.net_overage_rate >= floor_rate - _EPS:
        s, msg = (
            DealStatus.COMPLIANT,
            (
                f"Net overage rate {format_currency(terms.net_overage_rate, 2)} per unit clears the "
                f"{format_currency(floor_rate, 2)} overage floor."
            ),
        )
    else:
        s, msg = (
            DealStatus.REVIEW,
            (
                f"Net overage rate {format_currency(terms.net_overage_rate, 2)} per unit is below the "
                f"{format_currency(floor_rate, 2)} needed for incremental usage to earn target margin."
            ),
        )
    checks.append(RuleCheck("OVG-01", "Overage rate vs. unit cost", s, msg))

    overall = max((c.status for c in checks), key=lambda x: x.rank)
    return GuardrailResult(
        status=overall,
        checks=checks,
        economics=econ,
        adjustments=adj,
        cac_payback_months=payback,
        policy=policy,
    )


# --------------------------------------------------------------------------
# Approval memo
# --------------------------------------------------------------------------


def build_approval_memo(
    scenario_name: str,
    terms: DealTerms,
    result: GuardrailResult,
    unit_label: str,
    cohort_result: CohortResult | None = None,
    fix: FixRecommendation | None = None,
) -> str:
    """Plain-text memo suitable for pasting into a deal-desk ticket."""
    e = result.economics
    p = e.pricing
    a = result.adjustments
    lines = [
        f"DEAL DESK APPROVAL MEMO: {scenario_name} (synthetic deal)",
        f"Status: {result.status.value} -> {result.approver}",
        "",
        "Commercial terms",
        f"  Term: {terms.contract_term_months} months",
        f"  Platform fee: {format_currency(terms.base_platform_fee_monthly)} per month",
        (
            f"  Seats: {terms.committed_seats:,} at {format_currency(terms.list_seat_price_monthly)} list per month"
            if terms.committed_seats
            else "  Seats: none (usage commit)"
        ),
        f"  Included usage: {terms.total_included_units:,.0f} {unit_label} per month (pool)",
        f"  Forecast usage: {terms.actual_monthly_units:,.0f} {unit_label} per month",
        f"  Overage rate: {format_currency(terms.net_overage_rate, 2)} per {unit_label.rstrip('s')} net",
        f"  Contract discount: {format_pct(terms.contract_discount_pct)}"
        + (" (applies to overage)" if terms.discount_applies_to_overage else " (overage at list)"),
        "",
        "Economics (annual)",
        f"  List ACV: {format_currency(p.list_acv)}",
        f"  Total Net ACV: {format_currency(p.net_acv)}",
        f"  Blended effective discount: {format_pct(p.blended_discount_pct)}",
        f"  Gross profit: {format_currency(e.gross_profit)}",
        f"  Gross margin: {format_pct(e.gross_margin_pct)}",
        f"  CAC payback: {_fmt_months(result.cac_payback_months)}",
    ]
    if cohort_result is not None:
        lines += [
            f"  Year-3 NRR: {format_pct(cohort_result.year3_nrr, 0)}",
            f"  3-year LTV:CAC: {cohort_result.ltv_to_cac:.1f}x",
        ]
    lines += ["", "Policy checks"]
    for c in result.checks:
        lines.append(f"  [{c.status.value}] {c.code} {c.citation}")
    lines += ["", f"Path to {format_pct(a.target_gm_pct, 0)} gross margin"]
    if a.revenue_gap <= 0:
        lines.append("  Deal meets target. No adjustment required.")
    elif not math.isfinite(a.required_net_acv):
        lines.append("  Target is unreachable at the current support cost load.")
    else:
        lines.append(
            f"  Net ACV must rise by {format_currency(a.revenue_gap)} to {format_currency(a.required_net_acv)}. Any one of:"
        )
        if a.max_discount_pct is not None:
            lines.append(f"  - Reduce contract discount to {format_pct(a.max_discount_pct)} or less")
        if a.required_list_seat_price is not None:
            lines.append(f"  - Raise list seat price to {format_currency(a.required_list_seat_price, 2)} per month")
        if a.required_overage_multiplier is not None:
            lines.append(f"  - Raise overage multiplier to {a.required_overage_multiplier:.2f}x")
        if a.max_included_units is not None:
            basis = "per seat" if terms.included_units_basis == "per_seat" else "pooled"
            lines.append(f"  - Cut included usage to {a.max_included_units:,.1f} {unit_label} {basis} per month")
    if fix is not None and fix.needed:
        lines += ["", f"Recommended package (re-tested: {fix.result.status.value})"]
        lines += [f"  - {c}" for c in fix.changes]
        for c in fix.unresolved:
            lines.append(f"  - Still outside policy after the fix: {c.code} {c.citation}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Approval matrix
# --------------------------------------------------------------------------


def approval_matrix(policy: GuardrailPolicy, term_months: int = 12) -> pd.DataFrame:
    """Gross margin band x discount band -> approver, for one contract term.

    Payback (PAY-01) and overage (OVG-01) rules can escalate a deal beyond its
    cell; the matrix shows the margin and discount authority only.
    """
    t, f = policy.target_gm_pct, policy.floor_gm_pct
    std, exc = policy.standard_discount_limit(term_months), policy.exception_discount_limit(term_months)
    gm_bands = [
        (f"GM >= {format_pct(t, 0)}", DealStatus.COMPLIANT),
        (f"GM {format_pct(f, 0)} to {format_pct(t, 0)}", DealStatus.REVIEW),
        (f"GM < {format_pct(f, 0)}", DealStatus.BLOCKED),
    ]
    disc_bands = [
        (f"Discount <= {format_pct(std, 0)}", DealStatus.COMPLIANT),
        (f"Discount {format_pct(std, 0)} to {format_pct(exc, 0)}", DealStatus.REVIEW),
        (f"Discount > {format_pct(exc, 0)}", DealStatus.BLOCKED),
    ]
    data = {d_label: [max(g, d, key=lambda x: x.rank).approver for _, g in gm_bands] for d_label, d in disc_bands}
    return pd.DataFrame(data, index=pd.Index([g for g, _ in gm_bands], name="Gross margin"))


def matrix_cell(policy: GuardrailPolicy, terms: DealTerms, gm: float) -> tuple[int, int]:
    """(row, column) of a deal in approval_matrix()."""
    if gm >= policy.target_gm_pct - _EPS:
        row = 0
    elif gm >= policy.floor_gm_pct - _EPS:
        row = 1
    else:
        row = 2
    d, term = terms.contract_discount_pct, terms.contract_term_months
    if d <= policy.standard_discount_limit(term) + _EPS:
        col = 0
    elif d <= policy.exception_discount_limit(term) + _EPS:
        col = 1
    else:
        col = 2
    return row, col


# --------------------------------------------------------------------------
# Recommended fix
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class FixRecommendation:
    """Revised terms, the changes that produced them and the four-rule result on the revised terms."""

    terms: DealTerms
    changes: list[str]
    result: GuardrailResult

    @property
    def needed(self) -> bool:
        return bool(self.changes)

    @property
    def clears_policy(self) -> bool:
        return self.result.status is DealStatus.COMPLIANT

    @property
    def unresolved(self) -> list[RuleCheck]:
        """Rules still outside standard authority after the fix (for example PAY-01)."""
        return self.result.triggered


def _ceil_to(x: float, step: float) -> float:
    return math.ceil(round(x / step, 9)) * step


def recommend_fix(
    terms: DealTerms,
    costs: CostInputs,
    policy: GuardrailPolicy | None = None,
    cohort: CohortAssumptions | None = None,
) -> FixRecommendation:
    """Standard changes aimed at GM-01, DSC-01 and OVG-01, then a re-test against all four rules.

    The changes are applied in the order a deal desk would negotiate them, with
    rounding; this is a fixed sequence, not a search for the smallest change:
    1. Pull the discount back to the standard limit for the term.
    2. Price overage at or above the overage floor (multiplier rounded up to 0.05x).
    3. Close any remaining gap to target margin with seat price (rounded up to $1).
       Usage-commit deals with no seats shrink the included pool instead (rounded
       down to 100 units), which raises the effective commit rate; the platform
       fee is the last resort.
    """
    policy = policy or GuardrailPolicy()
    t = terms
    changes: list[str] = []

    limit = policy.standard_discount_limit(t.contract_term_months)
    if t.contract_discount_pct > limit + _EPS:
        changes.append(f"Reduce contract discount from {format_pct(t.contract_discount_pct)} to {format_pct(limit)}")
        t = t.model_copy(update={"contract_discount_pct": limit})

    floor_rate = overage_floor(costs, policy.target_gm_pct)

    def raise_overage(t: DealTerms) -> DealTerms:
        disc_factor = (1 - t.contract_discount_pct) if t.discount_applies_to_overage else 1.0
        below = t.net_overage_rate < floor_rate - _EPS
        if t.overage_units > 0 and t.overage_unit_price > 0 and math.isfinite(floor_rate) and below:
            mult = min(3.0, _ceil_to(floor_rate / (t.overage_unit_price * disc_factor), 0.05))
            if mult > t.overage_multiplier:
                changes.append(
                    f"Raise overage multiplier from {t.overage_multiplier:.2f}x to {mult:.2f}x "
                    f"({format_currency(t.overage_unit_price * mult, 2)} per unit)"
                )
                t = t.model_copy(update={"overage_multiplier": mult})
        return t

    t = raise_overage(t)

    adj = breakeven_adjustments(t, costs, policy.target_gm_pct)
    if adj.revenue_gap > _EPS and math.isfinite(adj.required_net_acv):
        if t.committed_seats > 0 and adj.required_list_seat_price is not None:
            price = _ceil_to(adj.required_list_seat_price, 1.0)
            changes.append(
                f"Raise list seat price from {format_currency(t.list_seat_price_monthly)} to {format_currency(price)} per month"
            )
            t = t.model_copy(update={"list_seat_price_monthly": price})
        elif adj.max_included_units is not None:
            pool = math.floor(round(adj.max_included_units / 100, 9)) * 100.0
            changes.append(f"Cut included usage from {t.included_monthly_units:,.0f} to {pool:,.0f} units per month")
            t = t.model_copy(update={"included_monthly_units": pool})
            # A smaller pool can create overage that was not there before; price it at the floor too.
            t = raise_overage(t)
        elif t.contract_discount_pct < 1:
            fee = _ceil_to(
                t.base_platform_fee_monthly + adj.revenue_gap / (MONTHS_PER_YEAR * (1 - t.contract_discount_pct)),
                100.0,
            )
            changes.append(
                f"Raise platform fee from {format_currency(t.base_platform_fee_monthly)} to {format_currency(fee)} per month"
            )
            t = t.model_copy(update={"base_platform_fee_monthly": fee})

    revised = DealTerms.model_validate(t.model_dump())
    # Re-test the revised terms against all four rules. PAY-01 has no lever in the
    # sequence above, so a payback breach can remain and is reported as unresolved.
    after = evaluate_guardrails(revised, costs, policy, cohort)
    return FixRecommendation(terms=revised, changes=changes, result=after)


def memo_to_markdown(memo: str) -> str:
    """Convert the plain-text memo to Markdown for download."""
    out: list[str] = []
    for i, line in enumerate(memo.splitlines()):
        if i == 0:
            out.append(f"# {line}")
        elif not line.strip():
            out.append("")
        elif not line.startswith(" "):
            out.append(f"## {line}")
        else:
            body = line.strip()
            out.append(body if body.startswith("- ") else f"- {body}")
    return "\n".join(out) + "\n"
