"""Presets, formatting, the approval memo and a headless run of the app.

Hand-computed expected values are written next to the assertions so the arithmetic can be
checked without running the code.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from model import (
    DealStatus,
    breakeven_adjustments,
    build_approval_memo,
    compute_unit_economics,
    evaluate_guardrails,
    format_currency,
    format_pct,
    load_scenarios,
    simulate_cohort_nrr,
)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- presets, formatting, memo, app


def test_presets_load_and_cover_distinct_outcomes():
    scenarios = load_scenarios(ROOT / "scenarios")
    assert len(scenarios) == 3
    statuses = set()
    for s in scenarios.values():
        r = evaluate_guardrails(s.deal, s.costs, s.policy, s.cohort)
        statuses.add(r.status)
        assert math.isfinite(r.cac_payback_months)
    assert DealStatus.COMPLIANT in statuses and DealStatus.REVIEW in statuses


def test_formatting():
    assert format_currency(142_500) == "$142,500"
    assert format_currency(-12_000) == "-$12,000"
    assert format_pct(0.742) == "74.2%"
    assert format_pct(1.18, 0) == "118%"


def test_memo_contains_status_and_citations(terms, costs, cohort):
    r = evaluate_guardrails(terms, costs, cohort=cohort)
    memo = build_approval_memo("Test Deal", terms, r, "M tokens", simulate_cohort_nrr(terms, costs, cohort))
    assert "Status: BLOCKED -> VP Finance / CCO Escalation" in memo
    assert "GM-01" in memo and "$78,600" in memo
    assert "Raise list seat price to $96.25" in memo


def test_app_runs_headless():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert [m.label for m in at.metric][:5] == ["Net ACV", "Gross Margin", "Blended Discount", "CAC Payback", "Year-3 NRR"]
    for preset in ("Enterprise API Commit", "Applied AI: Vertical SaaS"):
        at.sidebar.selectbox[0].select(preset).run()
        assert not at.exception


def test_app_guided_fix_moves_review_to_compliant():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert "REVIEW" in at.markdown[1].value
    next(b for b in at.button if b.label.startswith("Apply recommended fix")).click().run()
    assert not at.exception
    assert "COMPLIANT" in at.markdown[1].value
    assert any("Fix applied" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Reset to preset").click().run()
    assert "REVIEW" in at.markdown[1].value


def test_max_discount_lever_lands_on_target(terms, costs):
    rich = terms.model_copy(update={"list_seat_price_monthly": 200.0})
    adj = breakeven_adjustments(rich, costs, 0.75)
    assert adj.revenue_gap == 0
    assert adj.max_discount_pct is not None and adj.max_discount_pct > rich.contract_discount_pct
    at_max = rich.model_copy(update={"contract_discount_pct": adj.max_discount_pct})
    assert compute_unit_economics(at_max, costs).gross_margin_pct == pytest.approx(0.75)
