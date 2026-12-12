"""Generate the README diagrams as SVG.

Chart data comes from the model itself, so the figures always match the app.
Run from the repository root:

    python scripts/build_diagrams.py            # writes docs/diagrams/*.svg
    python scripts/build_diagrams.py --png      # also exports PNGs (needs playwright)
"""

from __future__ import annotations

import os
import sys
from html import escape
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from model import (  # noqa: E402
    format_pct,
    load_scenarios,
    recommend_fix,
)
from model.sensitivity import margin_compression_curve  # noqa: E402

OUT = ROOT / "docs" / "diagrams"

INK = "#0F172A"
SLATE = "#334155"
MID = "#475569"
MUTED = "#64748B"
LIGHT = "#94A3B8"
RULE = "#E2E8F0"
SURFACE = "#F8FAFC"
GREEN = "#16A34A"
AMBER = "#D97706"
RED = "#DC2626"
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


# --------------------------------------------------------------------------- primitives


def text(
    x: float, y: float, s: str, size: int = 14, color: str = SLATE, weight: int = 400, anchor: str = "start", spacing: float = 0.0
) -> str:
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" text-anchor="{anchor}"{ls}>{escape(s)}</text>'
    )


def rect(x: float, y: float, w: float, h: float, fill: str = "#FFFFFF", stroke: str = RULE, r: int = 10, sw: float = 1) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def arrow(x1: float, y1: float, x2: float, y2: float, color: str = LIGHT, width: float = 2) -> str:
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}" marker-end="url(#arrow)"/>'


def pill(x: float, y: float, label: str, color: str, w: float = 108) -> str:
    return rect(x, y, w, 28, fill=color, stroke=color, r=14) + text(
        x + w / 2, y + 19, label, size=13, color="#FFFFFF", weight=600, anchor="middle", spacing=0.6
    )


def svg(w: int, h: int, body: list[str]) -> str:
    defs = (
        "<defs><marker id='arrow' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' "
        f"orient='auto-start-reverse'><path d='M 0 0 L 10 5 L 0 10 z' fill='{LIGHT}'/></marker></defs>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>{defs}' + "".join(body) + "</svg>\n"
    )


# --------------------------------------------------------------------------- data


def coding_facts() -> dict[str, object]:
    """Illustrative case: the coding preset after the engine's fix, with usage starting at the included pool.

    All three pricing choices earn the same margin at signature. They differ only in what happens
    when usage grows past what the contract includes.
    """
    s = load_scenarios(ROOT / "scenarios")["AI Coding: Seat + Compute"]
    fixed = recommend_fix(s.deal, s.costs, s.policy).terms
    at_pool = fixed.model_copy(update={"actual_monthly_units": fixed.total_included_units})
    low = at_pool.model_copy(update={"overage_multiplier": 1.0})
    grid = np.round(np.arange(1.0, 4.01, 0.25), 2)
    return {
        "floor_priced": margin_compression_curve(at_pool, s.costs, grid),
        "low_priced": margin_compression_curve(low, s.costs, grid),
    }


# --------------------------------------------------------------------------- overview schematic


def overview() -> str:
    body: list[str] = []
    body.append(text(48, 54, "ENTERPRISE PRICING SCENARIO ENGINE", size=13, color=MUTED, weight=600, spacing=1.6))
    body.append(text(48, 98, "Inference cost on the quote, before approval.", size=32, color=INK, weight=700))

    top, h = 150, 380
    # Zone A: the problem
    body.append(text(48, top, "THE PROBLEM", size=12, color=MUTED, weight=600, spacing=1.4))
    problem = [
        ("Seats discounted", "at signature", "#FFFFFF", RULE, INK),
        ("Usage and inference", "cost grow after signing", "#FFFFFF", RULE, INK),
        ("Gross margin falls", "with no one approving it", "#FEF2F2", "#FCA5A5", RED),
    ]
    for i, (t1, t2, fill, stroke, color) in enumerate(problem):
        y = top + 20 + i * 122
        body.append(rect(48, y, 290, 96, fill=fill, stroke=stroke))
        body.append(text(70, y + 42, t1, size=19, color=color, weight=700))
        body.append(text(70, y + 68, t2, size=15, color=SLATE))
        if i < 2:
            body.append(arrow(193, y + 98, 193, y + 120, color=LIGHT, width=2))

    body.append(arrow(346, top + h / 2 + 10, 384, top + h / 2 + 10, color=MID, width=2.5))

    # Zone B: the engine
    ex, ew = 392, 416
    body.append(text(ex, top, "THE ENGINE", size=12, color=MUTED, weight=600, spacing=1.4))
    body.append(rect(ex, top + 20, ew, h - 10, fill=SURFACE, stroke=MID, r=12, sw=1.5))
    chips = ["Deal terms", "Usage forecast", "Model costs"]
    for i, c in enumerate(chips):
        cx = ex + 20 + i * 128
        body.append(rect(cx, top + 40, 120, 34, fill="#FFFFFF", stroke=LIGHT, r=17))
        body.append(text(cx + 60, top + 62, c, size=13, color=SLATE, weight=600, anchor="middle"))
    body.append(arrow(ex + ew / 2, top + 80, ex + ew / 2, top + 104, color=LIGHT, width=2))
    stages = [
        ("1", "Price", ["Inference cost", "and margin"]),
        ("2", "Check", ["Four approval", "rules"]),
        ("3", "Propose", ["Changes to", "the terms"]),
    ]
    for i, (n, t1, sub) in enumerate(stages):
        sx = ex + 20 + i * 128
        body.append(rect(sx, top + 110, 120, 132, fill=INK, stroke=INK, r=10))
        body.append(text(sx + 16, top + 140, n, size=13, color=LIGHT, weight=700))
        body.append(text(sx + 16, top + 168, t1, size=21, color="#FFFFFF", weight=700))
        for j, line in enumerate(sub):
            body.append(text(sx + 16, top + 196 + j * 18, line, size=13, color="#CBD5E1"))
    body.append(arrow(ex + ew / 2, top + 248, ex + ew / 2, top + 272, color=LIGHT, width=2))
    body.append(text(ex + 20, top + 296, "APPROVER", size=11, color=MUTED, weight=600, spacing=1.2))
    routes = [("Sales rep", GREEN), ("Deal Desk", AMBER), ("Finance", RED)]
    for i, (label, color) in enumerate(routes):
        rx = ex + 20 + i * 128
        body.append(rect(rx, top + 310, 120, 34, fill=color, stroke=color, r=17))
        body.append(text(rx + 60, top + 332, label, size=13, color="#FFFFFF", weight=700, anchor="middle"))

    body.append(arrow(816, top + h / 2 + 10, 854, top + h / 2 + 10, color=MID, width=2.5))

    # Zone C: the outcome
    ox = 862
    body.append(text(ox, top, "THE OUTCOME", size=12, color=MUTED, weight=600, spacing=1.4))
    outcomes = [
        ("Margin at 1x to 4x usage", "shown on the quote"),
        ("Approver set by the", "most severe rule"),
        ("Proposed changes", "re-tested on four rules"),
        ("Pricing policy as", "four testable rules"),
    ]
    for i, (t1, t2) in enumerate(outcomes):
        y = top + 20 + i * 92
        body.append(rect(ox, y, 290, 76, fill="#FFFFFF", stroke=RULE))
        body.append(f'<rect x="{ox}" y="{y}" width="5" height="76" rx="2" fill="{GREEN}"/>')
        body.append(text(ox + 22, y + 32, t1, size=17, color=INK, weight=700))
        body.append(text(ox + 22, y + 56, t2, size=15, color=SLATE))

    body.append(
        text(
            48,
            590,
            "Per-seat, usage-based, prepaid commitment and hybrid contracts. Synthetic deals; public list prices.",
            size=14,
            color=SLATE,
            weight=600,
        )
    )
    return svg(1200, 627, body)


# --------------------------------------------------------------------------- decision routing


def decision_flow() -> str:
    body: list[str] = []
    body.append(text(48, 54, "DECISION FLOW", size=13, color=MUTED, weight=600, spacing=1.6))
    body.append(text(48, 94, "How a deal is routed for approval.", size=28, color=INK, weight=700))

    def box(
        x: float, y: float, w: float, hh: float, title: str, lines: list[str], fill: str = "#FFFFFF", stroke: str = RULE
    ) -> None:
        body.append(rect(x, y, w, hh, fill=fill, stroke=stroke))
        body.append(text(x + 18, y + 32, title, size=17, color=INK, weight=700))
        for j, ln in enumerate(lines):
            body.append(text(x + 18, y + 56 + j * 20, ln, size=13, color=MUTED))

    mid = 300
    box(48, mid - 55, 180, 110, "Any deal", ["Seats, usage, commit,", "discount, term"])
    body.append(arrow(232, mid, 264, mid))
    box(268, mid - 55, 196, 110, "Price and cost", ["Net revenue, inference", "cost, gross margin"])
    body.append(arrow(468, mid, 500, mid))
    body.append(rect(504, mid - 125, 268, 250, fill=SURFACE, stroke=MID, r=12, sw=1.5))
    body.append(text(524, mid - 93, "Four approval rules", size=17, color=INK, weight=700))
    rules = [
        ("Gross margin", "vs. target and floor"),
        ("Discount", "vs. authority for the term"),
        ("CAC payback", "vs. maximum months"),
        ("Overage price", "vs. overage floor"),
    ]
    for j, (r1, r2) in enumerate(rules):
        y = mid - 60 + j * 46
        body.append(f'<circle cx="{530}" cy="{y - 5}" r="4" fill="{MID}"/>')
        body.append(text(544, y, r1, size=14, color=INK, weight=600))
        body.append(text(544, y + 18, r2, size=12, color=MUTED))

    outs = [
        ("COMPLIANT", GREEN, "Sales rep approves", "All four rules within standard authority"),
        ("REVIEW", AMBER, "Deal Desk / Strategy & Ops", "Any rule in the review band"),
        ("BLOCKED", RED, "VP Finance / CCO", "Any rule breached"),
    ]
    for i, (st, color, who, why) in enumerate(outs):
        y = mid - 150 + i * 112
        body.append(rect(836, y, 316, 100))
        body.append(pill(856, y + 14, st, color, w=112))
        body.append(text(856, y + 66, who, size=15, color=INK, weight=700))
        body.append(text(856, y + 87, why, size=12, color=MUTED))
        body.append(arrow(776, mid, 832, y + 50, color=LIGHT, width=1.8))

    fy = 480
    box(
        504,
        fy,
        268,
        96,
        "Proposed changes",
        ["Discount, overage, seat price or pool;", "re-tested on all four rules"],
        fill="#FFFFFF",
        stroke=INK,
    )
    blocked_bottom = mid - 150 + 2 * 112 + 100
    body.append(
        f'<path d="M 994 {blocked_bottom} L 994 {fy + 48} L 776 {fy + 48}" fill="none" stroke="{LIGHT}" '
        f'stroke-width="1.8" marker-end="url(#arrow)"/>'
    )
    body.append(text(790, fy + 40, "If REVIEW or BLOCKED", size=12, color=MID, weight=600))
    body.append(arrow(638, fy - 4, 638, mid + 129, color=INK, width=2))
    body.append(text(650, fy - 14, "re-test", size=12, color=MID, weight=600))
    return svg(1200, 600, body)


# --------------------------------------------------------------------------- architecture


def architecture() -> str:
    body: list[str] = []
    body.append(text(48, 54, "HOW IT IS BUILT", size=13, color=MUTED, weight=600, spacing=1.6))
    body.append(text(48, 92, "Pricing logic lives in model/. The app only displays it.", size=26, color=INK, weight=700))

    def box(x: float, y: float, w: float, h: float, title: str, sub: str, module: str = "", fill: str = "#FFFFFF") -> None:
        body.append(rect(x, y, w, h, fill=fill))
        body.append(text(x + 18, y + 30, title, size=16, color=INK, weight=600))
        body.append(text(x + 18, y + 52, sub, size=13, color=MUTED))
        if module:
            body.append(text(x + 18, y + 74, module, size=12, color=LIGHT, weight=500))

    top = 130
    body.append(text(48, top + 10, "INPUTS", size=12, color=MUTED, weight=600, spacing=1.4))
    ins = [
        ("Deal presets", "Coding, API commit, vertical SaaS", "scenarios/*.json"),
        ("Public list prices", "Cursor, Copilot, Claude, OpenAI", "data/benchmarks.json"),
        ("Deal-desk inputs", "Seats, discount, usage, model mix", "Streamlit sidebar"),
    ]
    for i, (t1, t2, m) in enumerate(ins):
        box(48, top + 28 + i * 112, 272, 92, t1, t2, m)

    body.append(rect(364, top + 18, 472, 352, fill=SURFACE, stroke=LIGHT, r=12, sw=1.2))
    body.append(
        text(388, top + 46, "MODEL LAYER: PYTHON, INPUTS VALIDATED WITH PYDANTIC", size=12, color=MID, weight=600, spacing=1.1)
    )
    core = [
        ("Pricing", "List, discount, net ACV", "tiers.py"),
        ("Unit economics", "Inference COGS, cohort NRR", "economics.py"),
        ("Approval policy", "4 rules, 3 approvers, changes", "economics.py"),
        ("Commit and ramp", "Drawdown, breakage, locks", "commit.py, ramp.py"),
        ("Packaging", "Tiers, fences, safe usage", "packaging.py"),
        ("Sensitivity", "Discount, usage, cache grids", "sensitivity.py"),
    ]
    for i, (t1, t2, m) in enumerate(core):
        cx = 388 + (i % 2) * 220
        cy = top + 64 + (i // 2) * 100
        box(cx, cy, 204, 88, t1, t2, m)

    body.append(text(880, top + 10, "OUTPUTS", size=12, color=MUTED, weight=600, spacing=1.4))
    outs = [
        ("Streamlit app", "6 views", "app.py"),
        ("Approval memo", "Ticket-ready, downloadable", "Markdown export"),
        ("CI on every push", "pytest, ruff, mypy", "GitHub Actions"),
    ]
    for i, (t1, t2, m) in enumerate(outs):
        box(880, top + 28 + i * 112, 272, 92, t1, t2, m)

    for i in range(3):
        y = top + 74 + i * 112
        body.append(arrow(320 + 4, y, 364 - 4, y))
        body.append(arrow(836 + 4, y, 880 - 4, y))
    return svg(1200, 570, body)


# --------------------------------------------------------------------------- margin chart


def margin_chart(f: dict) -> str:
    floor_c, low_c = f["floor_priced"], f["low_priced"]
    xs = list(floor_c["Usage Multiplier"])
    series = [
        (floor_c["With Overage Pricing"], GREEN, "Overage priced at the floor", "Holds target"),
        (low_c["With Overage Pricing"], AMBER, "Overage priced below the floor", "Converges below target"),
        (floor_c["Seat Only (No Overage)"], RED, "Per-seat pricing only, no overage", "Declines with usage"),
    ]
    body: list[str] = []
    body.append(text(48, 54, "GROSS MARGIN AS USAGE GROWS", size=13, color=MUTED, weight=600, spacing=1.6))
    body.append(text(48, 92, "Three ways to price usage, same margin at signature.", size=28, color=INK, weight=700))
    body.append(
        text(
            48,
            122,
            "Sample coding deal (synthetic), priced to 75% gross margin at signature.",
            14,
            MUTED,
        )
    )
    x0, x1, y0, y1 = 110, 820, 165, 530
    gmin, gmax = 0.475, 0.85

    def px(m: float) -> float:
        return x0 + (m - xs[0]) / (xs[-1] - xs[0]) * (x1 - x0)

    def py(g: float) -> float:
        return y1 - (g - gmin) / (gmax - gmin) * (y1 - y0)

    zones = (
        (0.75, gmax, "#F0FDF4", "Meets target"),
        (0.65, 0.75, "#FFFBEB", "Needs sign-off"),
        (gmin, 0.65, "#FEF2F2", "Below floor"),
    )
    for lo, hi, fill, label in zones:
        body.append(f'<rect x="{x0}" y="{py(hi):.1f}" width="{x1 - x0}" height="{py(lo) - py(hi):.1f}" fill="{fill}"/>')
        ly = py(hi) + 22 if hi == gmax else py(lo) - 10
        body.append(text(x1 - 12, ly, label, size=12, color=MUTED, weight=600, anchor="end"))
    for g in (0.5, 0.6, 0.7, 0.8):
        body.append(f'<line x1="{x0}" y1="{py(g)}" x2="{x1}" y2="{py(g)}" stroke="{RULE}" stroke-width="1"/>')
    for g in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85):
        body.append(text(x0 - 12, py(g) + 4, format_pct(g, 0), size=12, color=MUTED, anchor="end"))
    for g, color in ((0.75, GREEN), (0.65, RED)):
        body.append(
            f'<line x1="{x0}" y1="{py(g)}" x2="{x1}" y2="{py(g)}" stroke="{color}" stroke-width="1.5" stroke-dasharray="6 5"/>'
        )
    for m in (1, 2, 3, 4):
        body.append(text(px(m), y1 + 24, f"{m:g}x", size=13, color=SLATE, anchor="middle"))
    body.append(
        text((x0 + x1) / 2, y1 + 52, "Usage as a multiple of the included allowance", size=13, color=SLATE, anchor="middle")
    )
    body.append(f'<circle cx="{px(1):.1f}" cy="{py(float(floor_c["With Overage Pricing"].iloc[0])):.1f}" r="7" fill="{INK}"/>')
    body.append(text(px(1) + 14, py(0.75) - 14, "Signature", size=13, color=INK, weight=700))
    for ys, color, name, verdict in series:
        pts = " ".join(f"{px(m):.1f},{py(g):.1f}" for m, g in zip(xs, ys))
        body.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/>')
        last = float(ys.iloc[-1])
        body.append(f'<circle cx="{x1:.1f}" cy="{py(last):.1f}" r="6" fill="{color}" stroke="#FFFFFF" stroke-width="2"/>')
        ly = py(last) - (8 if color == GREEN else 0)
        body.append(text(x1 + 20, ly - 4, f"{format_pct(last, 0)}  {verdict}", size=17, color=INK, weight=700))
        body.append(text(x1 + 20, ly + 16, name, size=13, color=MUTED))
    return svg(1200, 627, body)


# --------------------------------------------------------------------------- build progression


def progression() -> str:
    body: list[str] = []
    body.append(text(48, 54, "BUILD HISTORY", size=13, color=MUTED, weight=600, spacing=1.6))
    body.append(text(48, 92, "Three versions and what comes next.", size=26, color=INK, weight=700))
    stages = [
        (
            "v1",
            "Measure",
            ["Inference cost on the quote", "Margin at 0.5x to 4x usage", "Four approval rules"],
            ["Named no approver and", "proposed no changes"],
        ),
        (
            "v2",
            "Decide and fix",
            ["Routing to 3 approval levels", "Changes in negotiating order", "Commitments, ramps, packaging"],
            ["No evidence it beat the", "rule teams already use"],
        ),
        (
            "v3",
            "Explain and compare",
            ["Discount-rule comparison", "Changes re-tested on 4 rules", "CFO memo and diagrams"],
            ["Synthetic deals and", "list prices only"],
        ),
        (
            "Next",
            "Real data",
            ["Price to P90 and P99 usage", "Actual serving cost", "Win rate against discount"],
            [],
        ),
    ]
    y_line, card_w, step = 150, 258, 282
    xs = [48 + i * step for i in range(4)]
    body.append(f'<line x1="{xs[0] + 16}" y1="{y_line}" x2="{xs[2] + 16}" y2="{y_line}" stroke="{INK}" stroke-width="3"/>')
    body.append(
        f'<line x1="{xs[2] + 16}" y1="{y_line}" x2="{xs[3] + 16}" y2="{y_line}" '
        f'stroke="{LIGHT}" stroke-width="3" stroke-dasharray="6 6"/>'
    )
    for x, (tag, title, added, gap) in zip(xs, stages):
        done = tag != "Next"
        ink, sub = (INK, SLATE) if done else (MID, MUTED)
        if done:
            body.append(f'<circle cx="{x + 16}" cy="{y_line}" r="16" fill="{INK}"/>')
            body.append(text(x + 16, y_line + 5, tag, size=12, color="#FFFFFF", weight=700, anchor="middle"))
        else:
            body.append(f'<circle cx="{x + 16}" cy="{y_line}" r="16" fill="#FFFFFF" stroke="{LIGHT}" stroke-width="3"/>')
            body.append(text(x + 16, y_line + 5, "+", size=16, color=MUTED, weight=700, anchor="middle"))
        top = y_line + 32
        body.append(rect(x, top, card_w, 250, fill=SURFACE if done else "#FFFFFF", stroke=RULE if done else LIGHT))
        body.append(text(x + 18, top + 34, f"{tag}  {title}" if done else f"{tag}: {title}", size=19, color=ink, weight=700))
        body.append(text(x + 18, top + 68, "ADDED" if done else "PLANNED", size=11, color=MUTED, weight=700, spacing=1.2))
        for j, line in enumerate(added):
            yy = top + 92 + j * 24
            body.append(f'<rect x="{x + 18}" y="{yy - 9}" width="6" height="6" fill="{ink if done else LIGHT}"/>')
            body.append(text(x + 32, yy, line, size=13, color=sub))
        if gap:
            body.append(text(x + 18, top + 186, "GAP IT LEFT", size=11, color=MUTED, weight=700, spacing=1.2))
            for j, line in enumerate(gap):
                body.append(text(x + 18, top + 208 + j * 19, line, size=13, color=sub))
    return svg(1200, 460, body)


def social_preview() -> str:
    """1280x640 card for the GitHub social preview. Figures come from the comparison grid."""
    from model.comparison import deal_grid, summarize

    c = summarize(deal_grid(load_scenarios(ROOT / "scenarios")))
    body: list[str] = []
    body.append(text(64, 92, "Will this AI deal still meet margin", size=40, color=INK, weight=700))
    body.append(text(64, 142, "if usage doubles?", size=40, color=INK, weight=700))
    body.append(text(64, 186, "A deal-desk pricing model that adds inference cost to the quote before approval.", 18, SLATE))
    steps = [
        ("Deal terms, usage", "and model prices"),
        ("Pricing model and", "four approval rules"),
        ("Approver and", "proposed changes"),
    ]
    for i, (a1, a2) in enumerate(steps):
        x = 64 + i * 392
        body.append(rect(x, 230, 344, 92, fill=SURFACE if i != 1 else INK, stroke=RULE if i != 1 else INK))
        color, sub = (INK, SLATE) if i != 1 else ("#FFFFFF", "#CBD5E1")
        body.append(text(x + 24, 268, a1, size=19, color=color, weight=700))
        body.append(text(x + 24, 296, a2, size=19, color=sub, weight=400))
        if i < 2:
            body.append(arrow(x + 352, 276, x + 386, 276, color=MID, width=2.5))
    metrics = [
        (
            format_pct(c.rule_approved_below_target_pct),
            ["of deals a discount-only rule approved", "missed the 75% margin target"],
        ),
        (
            f"{format_pct(c.engine_fix_clears_pct)} vs {format_pct(c.rule_fix_clears_pct)}",
            ["of out-of-policy deals fixed: proposed", "changes against capping the discount"],
        ),
        (
            "+" + format_pct(c.engine_fix_median_price_change_pct),
            ["median net price change from the", "proposed changes (win rate not modeled)"],
        ),
    ]
    for i, (big, lines) in enumerate(metrics):
        x = 64 + i * 392
        body.append(text(x, 412, big, size=40, color=INK, weight=700))
        for j, line in enumerate(lines):
            body.append(text(x, 446 + j * 24, line, size=16, color=SLATE))
    body.append(f'<line x1="64" y1="540" x2="1216" y2="540" stroke="{RULE}" stroke-width="1"/>')
    body.append(
        text(
            64,
            582,
            f"Synthetic data: {c.deals:,} generated deals from three sample deal types. "
            "Model prices are public list prices, checked 6 Dec 2026.",
            15,
            MUTED,
        )
    )
    return svg(1280, 640, body)


def sample_memo_html() -> str:
    """The approval memo for the coding preset, as a printable page."""
    from model import build_approval_memo, evaluate_guardrails, simulate_cohort_nrr

    sc = load_scenarios(ROOT / "scenarios")["AI Coding: Seat + Compute"]
    result = evaluate_guardrails(sc.deal, sc.costs, sc.policy, sc.cohort)
    cohort = simulate_cohort_nrr(sc.deal, sc.costs, sc.cohort)
    fix = recommend_fix(sc.deal, sc.costs, sc.policy, sc.cohort)
    memo = build_approval_memo(sc.name, sc.deal, result, sc.unit_label, cohort, fix)
    lines = memo.splitlines()
    deal = lines[0].split(": ", 1)[1]
    body = ["<h1>Deal desk approval memo</h1>", f"<p class='deal'>{escape(deal)}</p>"]
    for line in lines[1:]:
        if not line.strip():
            continue
        if line.startswith("  "):
            body.append(f"<li>{escape(line.strip().lstrip('- '))}</li>")
        elif line.startswith("Status:"):
            body.append(f"<p class='status'>{escape(line)}</p>")
        else:
            body.append(f"<h2>{escape(line)}</h2>")
    html = "\n".join(body).replace("</h2>\n<li>", "</h2>\n<ul><li>")
    html = html.replace("</li>\n<h2>", "</li></ul>\n<h2>") + "</ul>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body {{ font-family: {FONT}; color: {INK}; margin: 48px 56px; font-size: 12.5px; line-height: 1.5; }}
h1 {{ font-size: 22px; margin: 0 0 6px 0; }}
h2 {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: {MUTED}; margin: 20px 0 6px 0; }}
ul {{ margin: 0; padding-left: 18px; }} li {{ margin: 2px 0; color: {SLATE}; }}
.status {{ font-weight: 600; margin: 0 0 8px 0; }}
.deal {{ color: {SLATE}; margin: 0 0 4px 0; font-size: 14px; }}
.foot {{ margin-top: 28px; color: {MUTED}; font-size: 11px; border-top: 1px solid {RULE}; padding-top: 10px; }}
</style></head><body>{html}
<p class="foot">Synthetic data. The deal, the customer and the policy thresholds are made up. Model prices are public
list prices checked on 6 Dec 2026. Generated by scripts/build_diagrams.py from the model in this repository.</p>
</body></html>"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = coding_facts()
    files = {
        "overview.svg": overview(),
        "decision_flow.svg": decision_flow(),
        "social_preview.svg": social_preview(),
        "architecture.svg": architecture(),
        "margin_vs_usage.svg": margin_chart(f),
        "build_progression.svg": progression(),
    }
    for name, content in files.items():
        (OUT / name).write_text(content)
    if "--png" in sys.argv:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
            for name in files:
                svg_path = OUT / name
                w, h = (int(v) for v in svg_path.read_text().split('viewBox="0 0 ')[1].split('"')[0].split())
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
                page.goto(svg_path.as_uri())
                page.screenshot(path=str(svg_path.with_suffix(".png")))
                page.close()
            page = browser.new_page()
            page.set_content(sample_memo_html())
            page.pdf(path=str(ROOT / "docs" / "sample_approval_memo.pdf"), format="Letter", print_background=True)
            page.close()
            browser.close()
    print("wrote", ", ".join(files))


if __name__ == "__main__":
    main()
