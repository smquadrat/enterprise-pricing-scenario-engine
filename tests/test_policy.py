"""Approval rules, discount authority by term, the approval matrix and the recommended fix.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from model import (
    CostInputs,
    DealStatus,
    DealTerms,
    GuardrailPolicy,
    approval_matrix,
    breakeven_adjustments,
    build_approval_memo,
    compute_unit_economics,
    evaluate_guardrails,
    load_scenarios,
    matrix_cell,
    memo_to_markdown,
    recommend_fix,
    simulate_cohort_nrr,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- guardrails


def _terms_at_gm(terms: DealTerms, costs: CostInputs, gm: float) -> DealTerms:
    """Solve the seat price that lands the deal exactly on a gross margin."""
    adj = breakeven_adjustments(terms, costs, gm)
    return DealTerms.model_validate({**terms.model_dump(), "list_seat_price_monthly": adj.required_list_seat_price})


def test_gm_exactly_at_target_is_compliant(terms, costs):
    t = _terms_at_gm(terms, costs, 0.75)
    r = evaluate_guardrails(t, costs)
    assert compute_unit_economics(t, costs).gross_margin_pct == pytest.approx(0.75)
    assert r.checks[0].status is DealStatus.COMPLIANT


def test_gm_exactly_at_floor_is_review_and_below_is_blocked(terms, costs):
    at_floor = _terms_at_gm(terms, costs, 0.65)
    assert evaluate_guardrails(at_floor, costs).checks[0].status is DealStatus.REVIEW
    below = _terms_at_gm(terms, costs, 0.6499)
    assert evaluate_guardrails(below, costs).checks[0].status is DealStatus.BLOCKED


@pytest.mark.parametrize(
    "discount, expected",
    [(0.20, DealStatus.COMPLIANT), (0.2001, DealStatus.REVIEW), (0.35, DealStatus.REVIEW), (0.3501, DealStatus.BLOCKED)],
)
def test_discount_authority_boundaries(terms, costs, discount, expected):
    t = DealTerms.model_validate({**terms.model_dump(), "contract_discount_pct": discount})
    assert evaluate_guardrails(t, costs).checks[1].status is expected


def test_overall_status_is_most_severe_and_routes_approver(terms, costs):
    t = DealTerms.model_validate({**terms.model_dump(), "contract_discount_pct": 0.25})
    r = evaluate_guardrails(t, costs)
    assert r.status is DealStatus.BLOCKED  # GM well below floor dominates the discount review
    assert r.approver == "VP Finance / CCO Escalation"
    assert {c.code for c in r.triggered} >= {"GM-01", "DSC-01"}


def test_breakeven_levers_each_restore_target(terms, costs):
    adj = breakeven_adjustments(terms, costs, 0.75)
    # V = 16,200 + 2,400 + 6,000 = 24,600; R* = 24,600 / 0.20 = 123,000
    assert adj.required_net_acv == pytest.approx(123_000)
    assert adj.revenue_gap == pytest.approx(44_400)
    # Discount alone cannot close a $44,400 gap on $72,000 of discountable list.
    assert adj.max_discount_pct is None
    for update in (
        {"list_seat_price_monthly": adj.required_list_seat_price},
        {"overage_multiplier": adj.required_overage_multiplier},
    ):
        t = terms.model_copy(update=update)
        assert compute_unit_economics(t, costs).gross_margin_pct == pytest.approx(0.75)
    # Seat price: (123,000 - 78,600 + 48,000) / (100 x 12 x 0.80) = $96.25
    assert adj.required_list_seat_price == pytest.approx(96.25)


def test_payback_rule_uses_cohort(terms, costs, cohort):
    r = evaluate_guardrails(terms, costs, cohort=cohort)
    pay = next(c for c in r.checks if c.code == "PAY-01")
    assert r.cac_payback_months == pytest.approx(simulate_cohort_nrr(terms, costs, cohort).cac_payback_months)
    assert pay.status in (DealStatus.REVIEW, DealStatus.BLOCKED)  # 80k CAC on ~50k annual GP


# ---------------------------------------------------------------- term discount curve and approval matrix


@pytest.mark.parametrize(
    "term, discount, expected",
    [
        (24, 0.25, DealStatus.COMPLIANT),
        (24, 0.2501, DealStatus.REVIEW),
        (36, 0.45, DealStatus.REVIEW),
        (36, 0.4501, DealStatus.BLOCKED),
    ],
)
def test_longer_terms_earn_discount_authority(terms, costs, term, discount, expected):
    t = DealTerms.model_validate({**terms.model_dump(), "contract_term_months": term, "contract_discount_pct": discount})
    assert evaluate_guardrails(t, costs).checks[1].status is expected


def test_approval_matrix_and_cell(terms):
    policy = GuardrailPolicy()
    m = approval_matrix(policy, 12)
    assert m.shape == (3, 3)
    assert m.iat[0, 0] == "Auto-Approve (AE)"
    assert m.iat[0, 1] == m.iat[1, 0] == m.iat[1, 1] == "Deal Desk / Strategy & Ops Sign-Off"
    assert all(v == "VP Finance / CCO Escalation" for v in list(m.iloc[2]) + list(m.iloc[:, 2]))
    assert "Discount <= 25%" in approval_matrix(policy, 24).columns
    assert matrix_cell(policy, terms, 0.70) == (1, 0)  # 20% discount sits in the standard band
    assert matrix_cell(policy, terms.model_copy(update={"contract_discount_pct": 0.40}), 0.80) == (0, 2)


# ---------------------------------------------------------------- recommended fix


def test_recommended_fix_clears_policy_for_every_preset():
    for s in load_scenarios(ROOT / "scenarios").values():
        fix = recommend_fix(s.deal, s.costs, s.policy, s.cohort)
        r = evaluate_guardrails(fix.terms, s.costs, s.policy, s.cohort)
        assert r.status is DealStatus.COMPLIANT, s.name
        assert fix.result.status is r.status and fix.clears_policy
        before = evaluate_guardrails(s.deal, s.costs, s.policy, s.cohort)
        assert fix.needed == (before.status is not DealStatus.COMPLIANT)


def test_recommended_fix_steps_for_coding_preset():
    s = load_scenarios(ROOT / "scenarios")["AI Coding: Seat + Compute"]
    fix = recommend_fix(s.deal, s.costs, s.policy)
    assert fix.terms.contract_discount_pct == pytest.approx(0.20)
    # Overage floor $7.36 / $5.00 commit rate = 1.47x, rounded up to 1.50x
    assert fix.terms.overage_multiplier == pytest.approx(1.50)
    assert fix.terms.list_seat_price_monthly == pytest.approx(48.0)
    assert len(fix.changes) == 3


def test_recommended_fix_reports_payback_it_cannot_fix(terms, costs, cohort):
    # CAC so large that payback breaches PAY-01 whatever the price changes: the fix
    # has no payback lever, so the re-test must report the rule as unresolved.
    heavy = cohort.model_copy(update={"cac": 50_000_000})
    fix = recommend_fix(terms, costs, GuardrailPolicy(), heavy)
    assert not fix.clears_policy
    assert [c.code for c in fix.unresolved] == ["PAY-01"]
    assert fix.result.status is DealStatus.BLOCKED


def test_recommended_fix_cuts_pool_when_no_seats():
    s = load_scenarios(ROOT / "scenarios")["Enterprise API Commit"]
    fix = recommend_fix(s.deal, s.costs, s.policy)
    assert fix.terms.included_monthly_units < s.deal.included_monthly_units
    assert fix.terms.included_monthly_units % 100 == 0
    assert compute_unit_economics(fix.terms, s.costs).gross_margin_pct >= 0.75


def test_memo_markdown_export(terms, costs):
    r = evaluate_guardrails(terms, costs)
    md = memo_to_markdown(build_approval_memo("Test Deal", terms, r, "M tokens"))
    assert md.startswith("# DEAL DESK APPROVAL MEMO: Test Deal")
    assert "## Policy checks" in md and "- [BLOCKED] GM-01" in md
