# Changelog

![Build progression](docs/diagrams/build_progression.png)

## v3.0.0: Explain and compare

- Comparison with a discount-only approval rule on 2,430 synthetic deals (`model/comparison.py`, `scripts/compare_rules.py`).
- The recommended fix is re-tested against all four rules. A payback breach it cannot fix is reported as unresolved.
- A usage commit whose pool is cut now has any new overage priced at the overage floor.
- Recovery checks with planted answers (`tests/test_recovery.py`).
- Tests split by module: 60 tests.
- Overview, decision flow, margin, architecture and build progression diagrams, generated from the model by script.
- One-page CFO pricing memo.

## v2.0.0: Decide and fix

- Recommended fix: a fixed sequence of standard changes in negotiating order. The app applies it in one click.
- Approval memo with Markdown download; approval matrix by margin and discount band.
- Prepaid commit against pay-as-you-go: drawdown, breakage, rollover and true-up.
- Multi-year ramps with price locks; discount authority that grows with term.
- Small-model routing; packaging tiers with price fences and the usage a seat price can carry.
- Public list-price benchmarks with sources; assumptions page.
- 52 tests; pinned versions; ruff and mypy in CI.

## v1.0.0: Measure

- Hybrid pricing: platform fee, seats, pooled usage, overage, add-ons, discount and term.
- Inference cost with input and output mix and prompt caching.
- Four approval rules with single-lever breakevens to 75% gross margin.
- Discount-by-usage and cache-by-overage sensitivity grids.
- Three-year cohort NRR, CAC payback and LTV:CAC.
- Three synthetic presets; 33 tests; Streamlit app.
