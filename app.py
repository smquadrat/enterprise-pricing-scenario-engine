"""Inference-Cost Pricing Model for AI Deals: Streamlit front end.

All numbers come from model/. The UI holds no state beyond widget values.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from model import (
    CohortAssumptions,
    CommitTerms,
    CostInputs,
    DealStatus,
    DealTerms,
    GuardrailPolicy,
    RampTerms,
    Scenario,
    approval_matrix,
    build_approval_memo,
    build_ramp_schedule,
    evaluate_guardrails,
    format_compact_currency,
    format_currency,
    format_pct,
    load_scenarios,
    matrix_cell,
    memo_to_markdown,
    packaging_table,
    ramp_summary,
    recommend_fix,
    simulate_cohort_nrr,
    simulate_commit_drawdown,
    usage_boundary,
)
from model.benchmarks import load_benchmarks, model_api_table, seat_product_table
from model.sensitivity import (
    breakeven_discount_table,
    cache_overage_matrix,
    discount_usage_matrix,
    margin_compression_curve,
)

ROOT = Path(__file__).parent

INK = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
RULE = "#E2E8F0"
SURFACE = "#F8FAFC"
LIGHT = "#94A3B8"
GREEN = "#16A34A"
AMBER = "#D97706"
RED = "#DC2626"
STATUS_COLOR = {DealStatus.COMPLIANT: GREEN, DealStatus.REVIEW: AMBER, DealStatus.BLOCKED: RED}
STATUS_TINT = {DealStatus.COMPLIANT: "#DCFCE7", DealStatus.REVIEW: "#FEF3C7", DealStatus.BLOCKED: "#FEE2E2"}
APPROVER_STATUS = {s.approver: s for s in DealStatus}
APPROVER_SHORT = {
    DealStatus.COMPLIANT: "AE self-approve",
    DealStatus.REVIEW: "Deal Desk / S&O",
    DealStatus.BLOCKED: "VP Finance / CCO",
}
SLATE_SCALE = [[0.0, "#F8FAFC"], [0.35, "#CBD5E1"], [0.7, "#64748B"], [1.0, "#0F172A"]]

st.set_page_config(page_title="Inference-Cost Pricing Model for AI Deals", layout="wide")

st.markdown(
    f"""
    <style>
      .block-container {{ padding-top: 2rem; max-width: 1280px; }}
      h1, h2, h3, h4 {{ color: {INK}; letter-spacing: -0.01em; }}
      [data-testid="stMetric"] {{
        background: {SURFACE}; border: 1px solid {RULE}; border-radius: 6px; padding: 14px 16px;
      }}
      [data-testid="stMetricLabel"] p {{ color: {MUTED}; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }}
      [data-testid="stMetricValue"] {{ color: {INK}; font-size: 1.6rem; font-variant-numeric: tabular-nums; }}
      .pill {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 0.8rem;
               font-weight: 600; letter-spacing: 0.04em; color: #FFFFFF; }}
      .subtle {{ color: {MUTED}; font-size: 0.9rem; }}
      .note {{ color: {MUTED}; font-size: 0.9rem; margin: -6px 0 10px 0; }}
      .rule-row {{ border-left: 3px solid {RULE}; padding: 4px 0 4px 10px; margin: 4px 0; font-size: 0.9rem; }}
      .banner {{ border: 1px solid {RULE}; border-left: 4px solid var(--accent); background: {SURFACE};
                 border-radius: 6px; padding: 14px 18px; margin: 4px 0 8px 0; color: {SLATE}; }}
      .banner b {{ color: {INK}; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------
# Data and helpers
# --------------------------------------------------------------------------


@st.cache_data
def _scenario_payloads() -> dict[str, dict[str, Any]]:
    return {name: s.model_dump() for name, s in load_scenarios(ROOT / "scenarios").items()}


SCENARIOS: dict[str, Scenario] = {name: Scenario.model_validate(payload) for name, payload in _scenario_payloads().items()}
BENCHMARKS = load_benchmarks(ROOT / "data" / "benchmarks.json")


def base_layout(fig: go.Figure, height: int = 420, **kwargs: Any) -> go.Figure:
    fig.update_layout(
        template="simple_white",
        height=height,
        margin=dict(l=10, r=10, t=40, b=10),
        font=dict(family="Inter, -apple-system, Segoe UI, sans-serif", color=SLATE, size=13),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=RULE, font_color=INK),
        **kwargs,
    )
    fig.update_xaxes(linecolor=RULE, tickcolor=RULE, gridcolor=RULE)
    fig.update_yaxes(linecolor=RULE, tickcolor=RULE, gridcolor=RULE)
    return fig


def pill(status: DealStatus) -> str:
    return f'<span class="pill" style="background:{STATUS_COLOR[status]}">{status.value}</span>'


def months(m: float | None) -> str:
    if m is None or (isinstance(m, float) and math.isnan(m)):
        return ""
    if math.isinf(m):
        return "Not recovered"
    return f"{m:.1f} mo"


def chart_note(text: str) -> None:
    st.markdown(f"<div class='note'>{text}</div>", unsafe_allow_html=True)


def pct_int(x: float) -> int:
    return int(round(x * 100))


# --------------------------------------------------------------------------
# Sidebar: widget state lives in st.session_state, keyed per preset
# --------------------------------------------------------------------------


def preset_defaults(s: Scenario) -> dict[str, Any]:
    d, c, h = s.deal, s.costs, s.cohort
    return {
        "seats": d.committed_seats,
        "seatp": float(d.list_seat_price_monthly),
        "plat": float(d.base_platform_fee_monthly),
        "addon": float(d.enterprise_addon_monthly),
        "disc": pct_int(d.contract_discount_pct),
        "dov": d.discount_applies_to_overage,
        "term": d.contract_term_months,
        "incl": float(d.included_monthly_units),
        "act": float(d.actual_monthly_units),
        "ovp": float(d.overage_unit_price),
        "ovm": float(d.overage_multiplier),
        "inc": float(c.input_cost_per_unit),
        "outc": float(c.output_cost_per_unit),
        "ins": pct_int(c.input_token_share),
        "cache": pct_int(c.prompt_cache_hit_rate),
        "route": pct_int(c.small_model_route_pct),
        "cac": float(h.cac),
        "sx": pct_int(h.annual_seat_expansion_pct),
        "ug": pct_int(h.annual_usage_growth_pct),
        "ch": pct_int(h.annual_logo_churn_pct),
        "up": pct_int(h.annual_price_uplift_pct),
        "def": pct_int(h.inference_cost_deflation_pct),
    }


def key(k: str, name: str) -> str:
    return f"{k}-{name}"


def init_state(k: str, defaults: dict[str, Any]) -> None:
    for name, value in defaults.items():
        st.session_state.setdefault(key(k, name), value)


def seed(name: str) -> dict[str, Any]:
    """Widget kwargs. Under `streamlit run`, values come from session state; on a bare
    import (no runtime, as in CI) widgets ignore session state, so pass the preset value."""
    if st.runtime.exists():
        return {"key": key(k, name)}
    return {"key": key(k, name), "value": defaults[name]}


def reset_inputs(k: str, defaults: dict[str, Any]) -> None:
    for name, value in defaults.items():
        st.session_state[key(k, name)] = value
    st.session_state.pop(key(k, "applied"), None)


def apply_fix(k: str, fixed: DealTerms, before: dict[str, Any]) -> None:
    st.session_state[key(k, "disc")] = pct_int(fixed.contract_discount_pct)
    st.session_state[key(k, "ovm")] = float(fixed.overage_multiplier)
    st.session_state[key(k, "seatp")] = float(fixed.list_seat_price_monthly)
    st.session_state[key(k, "plat")] = float(fixed.base_platform_fee_monthly)
    st.session_state[key(k, "incl")] = float(fixed.included_monthly_units)
    st.session_state[key(k, "applied")] = before


with st.sidebar:
    st.markdown("### Scenario")
    preset_name = st.selectbox("Preset", list(SCENARIOS.keys()), index=0)
    preset = SCENARIOS[preset_name]
    st.caption(preset.description)
    k = preset_name
    defaults = preset_defaults(preset)
    init_state(k, defaults)
    unit = preset.unit_label
    unit_one = unit.rstrip("s")

    st.markdown("### Commercial terms")
    seats = st.number_input("Committed seats", 0, 100_000, step=10, **seed("seats"))
    seat_price = st.number_input("List seat price ($ / month)", 0.0, 5_000.0, step=1.0, **seed("seatp"))
    platform_fee = st.number_input("Platform fee or commit ($ / month)", 0.0, 10_000_000.0, step=500.0, **seed("plat"))
    addon = st.number_input(
        "Enterprise add-ons ($ / month)",
        0.0,
        1_000_000.0,
        step=500.0,
        help="SSO/SCIM, audit logging, dedicated VPC or capacity.",
        **seed("addon"),
    )
    discount = st.slider("Contract discount", 0, 60, format="%d%%", **seed("disc")) / 100
    disc_overage = st.checkbox("Discount applies to overage", **seed("dov"))
    term_kw: dict[str, Any] = {"key": key(k, "term")}
    if not st.runtime.exists():
        term_kw["index"] = [12, 24, 36].index(defaults["term"])
    term = st.selectbox("Contract term (months)", [12, 24, 36], **term_kw)

    st.markdown("### Usage")
    basis_label = "per seat" if preset.deal.included_units_basis == "per_seat" else "pooled"
    included = st.number_input(f"Included {unit} / month ({basis_label})", 0.0, 10_000_000.0, **seed("incl"))
    actual = st.number_input(f"Forecast {unit} / month", 0.0, 100_000_000.0, step=100.0, **seed("act"))
    overage_price = st.number_input(f"Overage commit rate ($ / {unit_one})", 0.0, 1_000.0, step=0.25, **seed("ovp"))
    overage_mult = st.slider("Overage multiplier", 0.5, 3.0, step=0.05, format="%.2fx", **seed("ovm"))

    st.markdown("### Inference cost")
    in_cost = st.number_input(f"Frontier input cost ($ / {unit_one})", 0.0, 100.0, step=0.05, **seed("inc"))
    out_cost = st.number_input(f"Frontier output cost ($ / {unit_one})", 0.0, 500.0, step=0.25, **seed("outc"))
    in_share = st.slider("Input token share", 50, 99, format="%d%%", **seed("ins")) / 100
    cache_hit = st.slider("Prompt cache hit rate", 0, 90, format="%d%%", **seed("cache")) / 100
    route = (
        st.slider(
            "Routed to small model",
            0,
            95,
            format="%d%%",
            **seed("route"),
            help="Share of usage served by a small model at its own token prices.",
        )
        / 100
    )

    with st.expander("Cohort assumptions"):
        cac = st.number_input("CAC ($)", 1_000.0, 50_000_000.0, step=5_000.0, **seed("cac"))
        seat_exp = st.slider("Annual seat expansion", -20, 100, format="%d%%", **seed("sx")) / 100
        usage_g = st.slider("Annual usage growth", -20, 200, format="%d%%", **seed("ug")) / 100
        churn = st.slider("Annual logo churn", 0, 50, format="%d%%", **seed("ch")) / 100
        uplift = st.slider("Annual price uplift", 0, 20, format="%d%%", **seed("up")) / 100
        deflation = st.slider("Inference cost deflation", 0, 80, format="%d%%", **seed("def")) / 100

    st.button("Reset to preset", on_click=reset_inputs, args=(k, defaults), width="stretch")

try:
    terms = DealTerms(
        base_platform_fee_monthly=platform_fee,
        committed_seats=int(seats),
        list_seat_price_monthly=seat_price,
        included_monthly_units=included,
        included_units_basis=preset.deal.included_units_basis if seats > 0 else "pooled",
        actual_monthly_units=actual,
        overage_unit_price=overage_price,
        overage_multiplier=overage_mult,
        enterprise_addon_monthly=addon,
        contract_discount_pct=discount,
        discount_applies_to_overage=disc_overage,
        discount_applies_to_addons=preset.deal.discount_applies_to_addons,
        contract_term_months=term,
    )
    costs = CostInputs(
        **{
            **preset.costs.model_dump(),
            "input_cost_per_unit": in_cost,
            "output_cost_per_unit": out_cost,
            "input_token_share": in_share,
            "output_token_share": round(1 - in_share, 6),
            "prompt_cache_hit_rate": cache_hit,
            "small_model_route_pct": route,
        }
    )
    cohort = CohortAssumptions(
        cac=cac,
        annual_seat_expansion_pct=seat_exp,
        annual_usage_growth_pct=usage_g,
        annual_logo_churn_pct=churn,
        annual_price_uplift_pct=uplift,
        inference_cost_deflation_pct=deflation,
    )
except ValidationError as exc:
    st.error("Inputs failed validation. " + "; ".join(e["msg"] for e in exc.errors()))
    st.stop()

policy: GuardrailPolicy = preset.policy
result = evaluate_guardrails(terms, costs, policy, cohort)
cohort_result = simulate_cohort_nrr(terms, costs, cohort)
econ = result.economics
pricing = econ.pricing

# --------------------------------------------------------------------------
# Header, guided story, KPIs
# --------------------------------------------------------------------------

st.markdown(
    f"<h1 style='margin-bottom:0'>Inference-Cost Pricing Model for AI Deals</h1>"
    f"<div class='subtle' style='margin:6px 0 14px 0'>{preset_name} (synthetic deal) &nbsp;&middot;&nbsp; "
    f"{pill(result.status)} &nbsp; <span style='color:{SLATE}'>{result.approver}</span></div>",
    unsafe_allow_html=True,
)

applied = st.session_state.get(key(k, "applied"))
at_defaults = all(st.session_state.get(key(k, n)) == v for n, v in defaults.items())
fix = recommend_fix(terms, costs, policy, cohort)
memo = build_approval_memo(preset_name, terms, result, unit, cohort_result, fix)

if applied is not None and result.status is DealStatus.COMPLIANT:
    st.markdown(
        f"<div class='banner' style='--accent:{GREEN}'><b>Fix applied.</b> Status moved from "
        f"{applied['status']} to COMPLIANT. Net ACV {applied['acv']} to {format_currency(pricing.net_acv)}; "
        f"gross margin {applied['gm']} to {format_pct(econ.gross_margin_pct)}. "
        "Use Reset to preset in the sidebar to see the original deal.</div>",
        unsafe_allow_html=True,
    )
elif result.status is not DealStatus.COMPLIANT:
    if at_defaults and preset.story:
        story = preset.story
    else:
        story = " ".join(c.citation for c in result.triggered)
    changes = "".join(f"<li>{c}</li>" for c in fix.changes) or "<li>No standard change clears policy. Escalate.</li>"
    changes += "".join(
        f"<li>Still outside policy after the fix: {c.code}. {c.citation}</li>" for c in fix.unresolved if fix.needed
    )
    st.markdown(
        f"<div class='banner' style='--accent:{STATUS_COLOR[result.status]}'>"
        f"<b>Why this deal needs sign-off.</b> {story}"
        f"<div style='margin-top:8px'><b>Recommended fix</b><ul style='margin:4px 0 0 0'>{changes}</ul></div></div>",
        unsafe_allow_html=True,
    )
    if fix.needed:
        fixed_status = fix.result.status
        st.button(
            f"Apply recommended fix ({result.status.value} to {fixed_status.value})",
            type="primary",
            on_click=apply_fix,
            args=(
                k,
                fix.terms,
                {
                    "status": result.status.value,
                    "acv": format_currency(pricing.net_acv),
                    "gm": format_pct(econ.gross_margin_pct),
                },
            ),
        )
else:
    st.markdown(
        f"<div class='banner' style='--accent:{GREEN}'><b>Deal clears policy.</b> "
        + (preset.story if at_defaults and preset.story else "All four rules are within standard authority.")
        + "</div>",
        unsafe_allow_html=True,
    )

kpis = st.columns(5)
kpis[0].metric("Net ACV", format_currency(pricing.net_acv))
kpis[1].metric("Gross Margin", format_pct(econ.gross_margin_pct))
kpis[2].metric("Blended Discount", format_pct(pricing.blended_discount_pct))
kpis[3].metric("CAC Payback", months(cohort_result.cac_payback_months))
kpis[4].metric("Year-3 NRR", format_pct(cohort_result.year3_nrr, 0))

tabs = st.tabs(
    [
        "Deal Desk",
        "Margin Sensitivity",
        "Commit and Ramp",
        "Packaging and Benchmarks",
        "3-Year Cohort",
        "Assumptions and Sources",
    ]
)

# --------------------------------------------------------------------------
# Tab 1: Deal desk
# --------------------------------------------------------------------------

with tabs[0]:
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown("#### Approval memo")
        chart_note("Status, approver and recommended changes for this deal.")
        st.code(memo, language=None, wrap_lines=True)
        slug = "".join(ch if ch.isalnum() else "_" for ch in preset_name.lower()).strip("_")
        st.download_button("Download memo (.md)", memo_to_markdown(memo), file_name=f"deal_memo_{slug}.md", mime="text/markdown")
    with right:
        st.markdown("#### Approval matrix")
        chart_note(f"Approver by margin band and discount band, {terms.contract_term_months}-month term.")
        matrix = approval_matrix(policy, terms.contract_term_months)
        matrix_status = matrix.apply(lambda c: c.map(APPROVER_STATUS))
        matrix = matrix_status.apply(lambda c: c.map(APPROVER_SHORT))
        matrix.columns = [c.replace("Discount ", "Disc. ") for c in matrix.columns]
        m_row, m_col = matrix_cell(policy, terms, econ.gross_margin_pct)

        def _style(df: pd.DataFrame) -> pd.DataFrame:
            css = pd.DataFrame("", index=df.index, columns=df.columns)
            for i in range(df.shape[0]):
                for j in range(df.shape[1]):
                    status = matrix_status.iat[i, j]
                    css.iat[i, j] = f"color: {STATUS_COLOR[status]};"
            status = matrix_status.iat[m_row, m_col]
            css.iat[m_row, m_col] = f"background-color: {STATUS_TINT[status]}; color: {INK};"
            return css

        st.table(matrix.style.apply(_style, axis=None))
        st.caption("Shaded cell is this deal. PAY-01 and OVG-01 can escalate a deal beyond its cell.")

        st.markdown("#### Policy checks")
        for c in result.checks:
            st.markdown(
                f"<div class='rule-row' style='border-left-color:{STATUS_COLOR[c.status]}'>"
                f"<b>{c.code}</b> &nbsp;<span style='color:{STATUS_COLOR[c.status]};font-weight:600'>{c.status.value}</span>"
                f"&nbsp; {c.citation}</div>",
                unsafe_allow_html=True,
            )

    st.markdown("#### List price to gross profit")
    chart_note("List price to gross profit, line by line.")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        steps = [
            ("List ACV", pricing.list_acv, "absolute"),
            ("Contract discount", -pricing.discount_annual, "relative"),
            ("Net ACV", pricing.net_acv, "total"),
            ("Inference COGS", -econ.inference_cogs, "relative"),
            ("Fixed infrastructure", -econ.infra_cogs, "relative"),
            ("Support and SE", -econ.support_se_cogs, "relative"),
            ("Onboarding (amortized)", -econ.onboarding_amortized, "relative"),
            ("Gross profit", econ.gross_profit, "total"),
        ]
        fig = go.Figure(
            go.Waterfall(
                orientation="h",
                y=[s[0] for s in steps],
                x=[s[1] for s in steps],
                measure=[s[2] for s in steps],
                text=[format_compact_currency(s[1]) for s in steps],
                textposition="outside",
                textfont=dict(color=INK),
                connector=dict(line=dict(color=RULE, width=1)),
                increasing=dict(marker=dict(color=SLATE)),
                decreasing=dict(marker=dict(color=LIGHT)),
                totals=dict(marker=dict(color=INK)),
                hovertemplate="%{y}: %{x:$,.0f}<extra></extra>",
                cliponaxis=False,
            )
        )
        base_layout(fig, height=380, showlegend=False)
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(tickprefix="$", tickformat="~s", showgrid=True, range=[0, pricing.list_acv * 1.2])
        st.plotly_chart(fig, width="stretch")
    with c2:
        rows = econ.pnl_rows()
        pnl = pd.DataFrame(
            {
                "Line item": [r[0] for r in rows],
                "Annual": [format_currency(r[1]) for r in rows],
                "% of Net ACV": [format_pct(r[1] / pricing.net_acv) if pricing.net_acv else "" for r in rows],
            }
        )
        st.dataframe(pnl, hide_index=True, width="stretch", height=422)

# --------------------------------------------------------------------------
# Tab 2: Sensitivity
# --------------------------------------------------------------------------


def add_threshold_contours(fig: go.Figure, x: Any, y: Any, z_pct: Any) -> None:
    for level, color, name in [
        (policy.floor_gm_pct * 100, RED, "Floor"),
        (policy.target_gm_pct * 100, GREEN, "Target"),
    ]:
        fig.add_trace(
            go.Contour(
                x=x,
                y=y,
                z=z_pct,
                contours=dict(start=level, end=level, size=1, coloring="lines", showlabels=False),
                line=dict(color=color, width=2.5),
                colorscale=[[0, color], [1, color]],
                showscale=False,
                hoverinfo="skip",
                name=f"{name} {level:.0f}%",
                showlegend=True,
            )
        )


with tabs[1]:
    st.markdown("#### Discount and usage")
    chart_note("Gross margin by contract discount and usage growth.")
    gm_a, _ = discount_usage_matrix(terms, costs)
    x = (gm_a.columns.to_numpy() * 100).round(1)
    usage_levels = gm_a.index.to_numpy()
    y = list(range(len(usage_levels)))
    usage_labels = [f"{m:g}x" for m in usage_levels]
    z = gm_a.to_numpy() * 100
    fig = go.Figure(
        go.Heatmap(
            x=x,
            y=y,
            z=z,
            colorscale=SLATE_SCALE,
            zmin=40,
            zmax=90,
            texttemplate="%{z:.1f}%",
            customdata=[[lbl] * len(x) for lbl in usage_labels],
            hovertemplate="Discount %{x:.0f}%<br>Usage %{customdata}<br>GM %{z:.1f}%<extra></extra>",
            colorbar=dict(title="GM %", ticksuffix="%", outlinewidth=0),
        )
    )
    add_threshold_contours(fig, x, y, z)
    fig.add_trace(
        go.Scatter(
            x=[terms.contract_discount_pct * 100],
            y=[list(usage_levels).index(1.0)],
            mode="markers",
            name="Current deal",
            marker=dict(symbol="circle-open", size=16, color=AMBER, line=dict(width=3)),
            hovertemplate="Current deal<extra></extra>",
        )
    )
    base_layout(fig, height=460, legend=dict(orientation="h", y=1.08, x=0))
    fig.update_xaxes(title="Contract discount", ticksuffix="%", dtick=5, showgrid=False)
    fig.update_yaxes(title="Usage multiplier (x forecast)", tickmode="array", tickvals=y, ticktext=usage_labels, showgrid=False)
    st.plotly_chart(fig, width="stretch")
    note = ""
    if terms.net_overage_rate > 0:
        ceiling = 1 - costs.support_and_se_pct_of_acv - econ.blended_cost_per_unit / terms.net_overage_rate
        note = (
            f" At the current net overage rate, gross margin converges to {format_pct(ceiling)}"
            " as usage grows, regardless of discount."
        )
    st.caption(
        f"Contours mark the {format_pct(policy.floor_gm_pct, 0)} floor and {format_pct(policy.target_gm_pct, 0)} target." + note
    )

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("#### Seat-only pricing")
        chart_note("Gross margin as usage grows, with and without overage billing.")
        curve = margin_compression_curve(terms, costs)
        fig = go.Figure()
        for col, color in [("With Overage Pricing", INK), ("Seat Only (No Overage)", LIGHT)]:
            fig.add_trace(
                go.Scatter(
                    x=curve["Usage Multiplier"],
                    y=curve[col] * 100,
                    mode="lines+markers",
                    name=col,
                    line=dict(color=color, width=2),
                    marker=dict(size=8),
                    hovertemplate=col + "<br>Usage %{x}x<br>GM %{y:.1f}%<extra></extra>",
                )
            )
        for level, color in [(policy.floor_gm_pct, RED), (policy.target_gm_pct, GREEN)]:
            fig.add_hline(y=level * 100, line=dict(color=color, width=1.5, dash="dot"))
        base_layout(fig, height=360, legend=dict(orientation="h", y=1.12, x=0))
        fig.update_xaxes(title="Usage multiplier", ticksuffix="x")
        fig.update_yaxes(title="Gross margin", ticksuffix="%")
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown("#### Caching and overage rate")
        chart_note("Gross margin by cache hit rate and overage price.")
        gm_b = cache_overage_matrix(terms, costs)
        bx = (gm_b.columns.to_numpy() * 100).round(0)
        rate_levels = gm_b.index.to_numpy()
        by = list(range(len(rate_levels)))
        rate_labels = [format_currency(r, 2) for r in rate_levels]
        bz = gm_b.to_numpy() * 100
        fig = go.Figure(
            go.Heatmap(
                x=bx,
                y=by,
                z=bz,
                colorscale=SLATE_SCALE,
                zmin=40,
                zmax=90,
                texttemplate="%{z:.0f}",
                customdata=[[lbl] * len(bx) for lbl in rate_labels],
                hovertemplate="Cache hit %{x:.0f}%<br>Overage %{customdata}<br>GM %{z:.1f}%<extra></extra>",
                colorbar=dict(title="GM %", ticksuffix="%", outlinewidth=0),
            )
        )
        add_threshold_contours(fig, bx, by, bz)
        base_layout(fig, height=360, legend=dict(orientation="h", y=1.12, x=0))
        fig.update_xaxes(title="Prompt cache hit rate", ticksuffix="%", dtick=10, showgrid=False)
        fig.update_yaxes(
            title=f"List overage rate ($ / {unit_one})", tickmode="array", tickvals=by, ticktext=rate_labels, showgrid=False
        )
        st.plotly_chart(fig, width="stretch")
        if terms.overage_units == 0:
            st.caption("Forecast usage sits inside the included pool, so overage rate has no effect at current volume.")

    st.markdown("#### Breakeven discount by usage level")
    chart_note("Highest discount that keeps target margin at each usage level.")
    be = breakeven_discount_table(terms, costs, policy.target_gm_pct, policy.floor_gm_pct)

    def _disc(v: float | None) -> str:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return "Not reachable"
        return "60.0% (cap)" if v >= 0.60 else format_pct(v)

    be_view = pd.DataFrame(
        {
            "Usage": [f"{m:.2f}x" for m in be["Usage Multiplier"]],
            f"Monthly {unit}": [f"{u:,.0f}" for u in be["Monthly Units"]],
            "GM at current discount": [format_pct(v) for v in be["GM at Current Discount"]],
            f"Max discount at {format_pct(policy.target_gm_pct, 0)} GM": [_disc(v) for v in be["Max Discount at Target"]],
            f"Max discount at {format_pct(policy.floor_gm_pct, 0)} GM": [_disc(v) for v in be["Max Discount at Floor"]],
        }
    )
    st.dataframe(be_view, hide_index=True, width="stretch")
    st.caption(
        f"Overage floor: {format_currency(result.adjustments.overage_floor, 2)} per {unit_one} net. "
        "Below this rate, each extra unit of usage lowers gross margin."
    )

# --------------------------------------------------------------------------
# Tab 3: Commit and ramp
# --------------------------------------------------------------------------

with tabs[2]:
    st.markdown("#### Prepaid commit versus pay-as-you-go")
    chart_note("Credit drawdown, unused credits and true-up under a prepaid commitment.")
    pc = preset.commit
    cc = st.columns(6)
    commit_amt = cc[0].number_input(
        "Annual commit ($)", 1_000.0, 100_000_000.0, float(pc.annual_commit), step=10_000.0, key=key(k, "c-amt")
    )
    commit_disc = (
        cc[1].slider("Commit discount", 0, 60, pct_int(pc.commit_discount_pct), format="%d%%", key=key(k, "c-disc")) / 100
    )
    start_units = cc[2].number_input(
        f"Starting {unit} / month", 0.0, 100_000_000.0, float(pc.starting_monthly_units), step=100.0, key=key(k, "c-start")
    )
    growth = (
        cc[3].slider("Monthly usage growth", -10, 20, pct_int(pc.monthly_usage_growth_pct), format="%d%%", key=key(k, "c-g"))
        / 100
    )
    rollover = cc[4].slider("Rollover of unused", 0, 100, pct_int(pc.rollover_pct), format="%d%%", key=key(k, "c-roll")) / 100
    trueup_basis = cc[5].selectbox(
        "True-up rate", ["list", "commit"], index=["list", "commit"].index(pc.true_up_rate), key=key(k, "c-tu")
    )
    commit_terms = CommitTerms(
        **{
            **pc.model_dump(),
            "annual_commit": commit_amt,
            "commit_discount_pct": commit_disc,
            "starting_monthly_units": start_units,
            "monthly_usage_growth_pct": growth,
            "rollover_pct": rollover,
            "true_up_rate": trueup_basis,
        }
    )
    cr = simulate_commit_drawdown(commit_terms, costs.blended_cost_per_unit)
    m = st.columns(5)
    m[0].metric("Utilization", format_pct(cr.utilization_pct))
    m[1].metric("Breakage", format_currency(cr.breakage))
    m[2].metric("True-Up", format_currency(cr.true_up))
    m[3].metric("Saving vs PAYG", format_pct(cr.customer_savings_pct))
    m[4].metric("GM Commit / PAYG", f"{format_pct(cr.commit_gm_pct, 0)} / {format_pct(cr.payg_gm_pct, 0)}")

    mo = cr.monthly
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=mo.index,
            y=mo["Credit Balance"],
            mode="lines",
            name="Credit balance (end of month)",
            line=dict(color=INK, width=2),
            fill="tozeroy",
            fillcolor="rgba(15,23,42,0.08)",
            hovertemplate="Month %{x}<br>Balance %{y:$,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=mo.index,
            y=mo["True-Up Billed"],
            name="True-up billed",
            marker=dict(color=LIGHT),
            hovertemplate="Month %{x}<br>True-up %{y:$,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=mo.index,
            y=mo["Breakage"],
            name="Breakage at year end",
            marker=dict(color=AMBER),
            hovertemplate="Month %{x}<br>Breakage %{y:$,.0f}<extra></extra>",
        )
    )
    base_layout(fig, height=340, barmode="group", legend=dict(orientation="h", y=1.14, x=0))
    fig.update_xaxes(title="Contract month", dtick=3)
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    st.plotly_chart(fig, width="stretch")
    st.caption(
        f"Commit rate {format_currency(commit_terms.commit_rate, 2)} per {unit_one} against "
        f"{format_currency(commit_terms.list_rate_per_unit, 2)} pay-as-you-go. Effective rate paid "
        f"{format_currency(cr.effective_rate, 2)}. Breakage is revenue with no serving cost; true-up is billed at the "
        f"{commit_terms.true_up_rate} rate."
    )

    st.markdown("#### Ramped multi-year deal")
    pr = preset.ramp
    ramp_term = len(pr.seat_ramp_pct) * 12
    chart_note(f"{ramp_term}-month ramp: net price against list and gross margin by contract year.")
    rc = st.columns(3)
    lock = rc[0].checkbox("Lock year-1 prices for the term", pr.price_lock, key=key(k, "r-lock"))
    ramp_uplift = (
        rc[1].slider("Annual list price increase", 0, 20, pct_int(pr.list_price_uplift_pct), format="%d%%", key=key(k, "r-up"))
        / 100
    )
    rc[2].markdown(
        f"<div class='subtle' style='padding-top:8px'>Ramp: {' / '.join(format_pct(r, 0) for r in pr.seat_ramp_pct)} "
        f"of committed {'seats' if terms.committed_seats else 'spend'} by contract year.</div>",
        unsafe_allow_html=True,
    )
    ramp = RampTerms(seat_ramp_pct=pr.seat_ramp_pct, list_price_uplift_pct=ramp_uplift, price_lock=lock)
    sched = build_ramp_schedule(terms, costs, ramp)
    summ = ramp_summary(sched)
    r1, r2 = st.columns([3, 2], gap="large")
    with r1:
        view = pd.DataFrame(
            {
                "Seats": sched["Seats"].map(lambda v: f"{v:,}"),
                f"Monthly {unit}": sched["Monthly Units"].map(lambda v: f"{v:,.0f}"),
                "List ACV": sched["List ACV"].map(format_currency),
                "Net ACV": sched["Net ACV"].map(format_currency),
                "Effective Discount": sched["Effective Discount %"].map(format_pct),
                "Gross Margin": sched["Gross Margin %"].map(format_pct),
            },
            index=sched.index,
        )
        st.table(view)
        st.caption(
            f"TCV {format_currency(summ['TCV'])} against {format_currency(summ['List TCV'])} at list: "
            f"{format_pct(summ['Effective Discount %'])} effective discount over the term, including the value of the price lock."
        )
    with r2:
        curve_df = pd.DataFrame(
            {
                "Term": [f"{t} months" for t in (12, 24, 36)],
                "Standard authority": [format_pct(policy.standard_discount_limit(t)) for t in (12, 24, 36)],
                "Exception authority": [format_pct(policy.exception_discount_limit(t)) for t in (12, 24, 36)],
            }
        )
        st.markdown("**Multi-year discount curve**")
        st.table(curve_df.set_index("Term"))
        st.caption("Longer committed terms earn more discount authority. A price lock is another way to pay for term.")

# --------------------------------------------------------------------------
# Tab 4: Packaging and benchmarks
# --------------------------------------------------------------------------

with tabs[3]:
    st.markdown("#### Packaging ladder and price fences")
    chart_note("Included usage per tier against the margin-safe limit.")
    pk = packaging_table(preset.packaging, costs, policy.target_gm_pct, terms.contract_discount_pct)

    def _units(v: float) -> str:
        return "Unlimited" if math.isinf(v) else f"{v:,.1f}"

    pk_view = pd.DataFrame(
        {
            "Tier": pk["Tier"],
            "Net price / month": [
                f"{format_currency(p)} {'per seat' if b == 'Per seat' else 'per contract'}" if p > 0 else "Usage only"
                for p, b in zip(pk["Net Price / Month"], pk["Basis"])
            ],
            f"Included {unit}": pk["Included Units"].map(_units),
            f"Margin-safe {unit}": [
                _units(v) if p > 0 else "n/a" for v, p in zip(pk["Margin-Safe Units"], pk["Net Price / Month"])
            ],
            "GM at full pool": pk["GM at Full Pool"].map(lambda v: "n/a" if v is None or pd.isna(v) else format_pct(v)),
            "Overage rate": pk["Overage Rate"].map(lambda v: format_currency(v, 2)),
            "Fence": pk["Fence"],
        }
    )
    st.table(pk_view.set_index("Tier"))
    st.caption(
        f"Prices shown at the deal's {format_pct(terms.contract_discount_pct)} discount. Margin-safe units are the usage a "
        f"price can carry at {format_pct(policy.target_gm_pct, 0)} gross margin; past that point usage must be metered."
    )
    if terms.committed_seats > 0:
        per_seat = terms.actual_monthly_units / terms.committed_seats
        net_seat = terms.list_seat_price_monthly * (1 - terms.contract_discount_pct)
        boundary = usage_boundary(net_seat, costs, policy.target_gm_pct)
        b = st.columns(3)
        b[0].metric(f"Forecast {unit} per Seat", f"{per_seat:,.1f}")
        b[1].metric("Seat-vs-Usage Boundary", f"{boundary:,.1f}")
        b[2].metric("Usage Billed Beyond Boundary", format_pct(max(0.0, 1 - boundary / per_seat)) if per_seat else "0.0%")
        st.caption(
            f"At {format_currency(net_seat, 2)} net per seat, the seat price alone covers {boundary:,.1f} {unit} per seat "
            "at target margin. Everything above it needs overage pricing at or above the overage floor."
        )

    st.markdown("#### Public list-price benchmarks")
    chart_note("This deal's prices and unit cost against public list prices.")
    seat_df = seat_product_table(BENCHMARKS)
    st.dataframe(
        seat_df,
        hide_index=True,
        width="stretch",
        column_config={
            "List $ / Month": st.column_config.NumberColumn(format="$%d"),
            "Source": st.column_config.LinkColumn(display_text="source"),
        },
    )
    if terms.committed_seats > 0:
        st.caption(
            f"This deal: {format_currency(terms.list_seat_price_monthly)} list, "
            f"{format_currency(terms.list_seat_price_monthly * (1 - terms.contract_discount_pct), 2)} net per seat per month."
        )
    api_df = model_api_table(BENCHMARKS, costs)
    st.dataframe(
        api_df,
        hide_index=True,
        width="stretch",
        column_config={
            "Input $/M": st.column_config.NumberColumn(format="$%.2f"),
            "Output $/M": st.column_config.NumberColumn(format="$%.2f"),
            "Blended $/M at Deal Mix": st.column_config.NumberColumn(format="$%.3f"),
            "Source": st.column_config.LinkColumn(display_text="source"),
        },
    )
    st.caption(
        f"Blended at this deal's {format_pct(costs.input_token_share, 0)} input share and "
        f"{format_pct(costs.prompt_cache_hit_rate, 0)} cache hit rate, using each provider's cache-read multiplier. "
        f"This deal's modeled unit cost: {format_currency(costs.blended_cost_per_unit, 3)} per {unit_one} "
        f"with {format_pct(costs.small_model_route_pct, 0)} routed to a small model. "
        f"List prices checked {BENCHMARKS['checked_on']}."
    )

# --------------------------------------------------------------------------
# Tab 5: Cohort
# --------------------------------------------------------------------------

with tabs[4]:
    st.markdown("#### 3-year cohort")
    chart_note("Expansion, CAC payback and gross margin over three years as inference cost falls.")
    tbl = cohort_result.table
    money_cols = ["Retained Seat ARR", "Expansion & Usage ARR", "Total ARR", "COGS", "Gross Profit", "Cumulative Gross Profit"]
    view = pd.DataFrame(index=tbl.index)
    for col in tbl.columns:
        if col in money_cols:
            view[col] = tbl[col].map(format_currency)
        elif col == "CAC Payback (Months)":
            view[col] = tbl[col].map(months)
        elif col == "LTV:CAC (Cumulative)":
            view[col] = tbl[col].map(lambda v: f"{v:.1f}x")
        elif col == "Cumulative NRR %":
            view[col] = tbl[col].map(lambda v: format_pct(v, 0))
        else:
            view[col] = tbl[col].map(format_pct)
    st.dataframe(view.T, width="stretch")
    st.caption(
        f"CAC {format_currency(cohort_result.cac)}. Payback {months(cohort_result.cac_payback_months)}. "
        f"3-year LTV:CAC {cohort_result.ltv_to_cac:.1f}x on undiscounted gross profit. "
        "Logo churn enters as a survival probability. ARR is an expected value."
    )

    fig = go.Figure()
    for col, color in [("Retained Seat ARR", INK), ("Expansion & Usage ARR", LIGHT)]:
        fig.add_trace(
            go.Bar(
                x=tbl.index,
                y=tbl[col],
                name=col,
                marker=dict(color=color, line=dict(color="#FFFFFF", width=2)),
                hovertemplate=col + " %{y:$,.0f}<extra></extra>",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=tbl.index,
            y=tbl["Total ARR"],
            mode="text",
            text=[format_compact_currency(v) for v in tbl["Total ARR"]],
            textposition="top center",
            textfont=dict(color=INK),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    base_layout(fig, height=320, barmode="stack", bargap=0.45, legend=dict(orientation="h", y=1.15, x=0, traceorder="normal"))
    fig.update_yaxes(tickprefix="$", tickformat="~s", title="ARR")
    st.plotly_chart(fig, width="stretch")

    st.markdown("#### Preset comparison")
    chart_note("Current deal against each preset at its default terms.")

    def summarize(label: str, t: DealTerms, c: CostInputs, h: CohortAssumptions, pol: GuardrailPolicy) -> dict[str, str]:
        r = evaluate_guardrails(t, c, pol, h)
        cres = simulate_cohort_nrr(t, c, h)
        e = r.economics
        return {
            "Scenario": label,
            "Status": r.status.value,
            "Net ACV": format_currency(e.net_acv),
            "Gross Margin": format_pct(e.gross_margin_pct),
            "Blended Discount": format_pct(e.pricing.blended_discount_pct),
            "Overage Share of ACV": format_pct(e.pricing.overage_arr / e.net_acv if e.net_acv else 0),
            "Blended Unit Cost": format_currency(e.blended_cost_per_unit, 2),
            "Overage Floor": format_currency(r.adjustments.overage_floor, 2),
            "CAC Payback": months(cres.cac_payback_months),
            "Year-3 NRR": format_pct(cres.year3_nrr, 0),
            "3-Yr LTV:CAC": f"{cres.ltv_to_cac:.1f}x",
        }

    comp_rows = [summarize("Current inputs", terms, costs, cohort, policy)]
    comp_rows += [summarize(f"{n} (preset)", s.deal, s.costs, s.cohort, s.policy) for n, s in SCENARIOS.items()]
    st.dataframe(pd.DataFrame(comp_rows).set_index("Scenario").T, width="stretch")

# --------------------------------------------------------------------------
# Tab 6: Assumptions
# --------------------------------------------------------------------------

with tabs[5]:
    st.markdown((ROOT / "docs" / "ASSUMPTIONS.md").read_text())

st.markdown(
    "<div class='subtle' style='margin-top:28px'>All deals are synthetic. Model and product prices come from "
    "public list pages, checked on 6 Dec 2026.</div>",
    unsafe_allow_html=True,
)
