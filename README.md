# Pricing inference cost into AI deals before approval

I built a deal-desk pricing model in Python that adds inference cost to AI software deals before
they go for approval. It works out gross margin at forecast usage and at up to four times forecast,
tests the deal against four approval rules (gross margin, discount authority, CAC payback and a
minimum overage price, the overage floor) and routes it to the sales rep, the deal desk or finance. When a deal fails,
it proposes standard changes to the terms and re-tests them.

I compared it with the rule many deal desks use today: approve if the discount is within the rep's
authority and fix an over-limit deal by pulling the discount back. On 2,430 synthetic deals:

- **43.7% of the deals the discount rule approved missed the 75% margin target** (29.6% to 57.2%
  across the three deal types), rising to 50.8% when usage doubled.
- **Capping the discount fixed 11.6% of the deals outside policy. The model's changes fixed
  83.3%.** Every deal it left open was a CAC payback breach, which its changes do not target.
- The discount rule rarely approved a deal below the 65% margin floor: 0.6% (2.7% when usage
  doubled).
- The model's changes raised the median net price by 13.4% (9.3% to 19.4% by deal type). I did
  not model the effect on win rate.

The deals and policy thresholds are synthetic. Model and product prices come from public list pages,
checked on 6 Dec 2026. See [Limitations](#limitations) before reading anything into the figures.

The deal-desk example in my essay [Cheap tokens change who wins](https://sebastianquadrat.com/writing/cheap-tokens-change-who-wins/)
comes from this model. [A short summary of the model](https://sebastianquadrat.com/work/#pricing) is on my website.

![Overview: deal terms and usage go in, the model prices and tests the deal and each deal leaves with an approver and proposed changes](docs/diagrams/overview.png)

## What it does

- Prices seat, usage-based, prepaid commitment and hybrid deals, including ramps and price locks.
- Costs inference from the input and output token mix, prompt caching and the share of traffic
  sent to a smaller model, using public Anthropic and OpenAI list prices.
- **Finds the overage floor.** Below it, extra usage lowers margin, so margin tops out under
  target however much the customer grows. A bigger or smaller discount does not change that; the
  overage price or the seat price has to move.
- Writes an approval memo for the deal desk ticket, with the approver and the proposed changes.
- It does not know your win rates, your real serving cost or how usage spreads across seats.

## How the comparison works

The grid crosses the three sample deals with nine discounts (0% to 40%), six usage levels (0.5x to
4x the included allowance), five overage prices (0.6x to 1.5x the floor) and three terms. Each deal
is scored twice, once under the discount rule and once under the model. Both outcomes are judged
by the same four rules. `python scripts/compare_rules.py` prints the table and
`tests/test_comparison.py` pins the figures quoted above.

The grid is deliberately harsh: 73% of its deals fall outside policy. The percentages describe this
grid, not a real pipeline.

## How it works

![How a deal is routed for approval](docs/diagrams/decision_flow.png)

The overage floor is inference cost per unit divided by (1 - support cost share - target margin).
At a 75% target and 4% support cost, a unit that costs $1.55 to serve has to sell for at least
$7.36.

A few decisions behind the design:

- **Four rules.** Margin and discount are what most deal desks check already. I added CAC payback
  because a margin-compliant deal can still take years to earn back what it cost to win. I added
  the overage floor because it catches a margin problem that a discount change cannot fix.
- **Changes in negotiating order.** The model first pulls the discount back to the standard limit,
  because that is the rep's own concession. Next it raises overage to the floor, then raises the
  seat price. For a usage commitment with no seats it shrinks the included pool instead. This is a
  fixed sequence with rounding. It does not search for the smallest possible change.
- **Left out on purpose.** Payment terms, list-price uplifts and multi-year prepayment are not
  levers in the proposed changes. CAC payback has no lever either, which is why payback breaches
  stay open in the comparison.

The first version of the margin chart started from the coding deal as quoted, where usage was
already well past the included allowance. The two overage lines sat flat a few points apart and
the chart did not show why they differ. The chart now starts all three options at the same margin
on the day the deal is signed:

![Gross margin as usage grows under three ways to price usage](docs/diagrams/margin_vs_usage.png)

Formulas are in [METHODOLOGY.md](docs/METHODOLOGY.md) and sources in
[ASSUMPTIONS.md](docs/ASSUMPTIONS.md). A one-page [pricing memo for a CFO](docs/pricing_memo.md)
turns the method into four policy recommendations. A
[sample approval memo](docs/sample_approval_memo.pdf) shows what the deal desk receives for one
synthetic deal.

## Build history

![Build history: v1 measure, v2 decide and fix, v3 explain and compare](docs/diagrams/build_progression.png)

| Version | What it added | Gap it left |
|---|---|---|
| v1: Measure | Inference cost on the quote, margin from 0.5x to 4x usage, four approval rules, three-year retention and payback | Flagged deals but named no approver and proposed no changes |
| v2: Decide and fix | Approval routing, proposed changes in negotiating order, prepaid commitments, ramps, packaging, public price benchmarks | No evidence that the approach beat the rule teams already use |
| v3: Explain and compare | The discount-rule comparison, a re-test of the proposed changes against all four rules, recovery checks, the CFO memo and diagrams | Still synthetic (see Limitations) |

Details are in [CHANGELOG.md](CHANGELOG.md).

## Limitations

What I left out and what would break first with real data:

1. **Usage spread across seats.** Usage is a flat monthly average per deal. Margin risk concentrates
   in the heaviest users, so pricing to P90 and P99 usage would change the margin figures. I would
   fix this first.
2. **Serving cost.** Costs come from list prices. Actual cost by model, cache hit rate and region
   would replace them.
3. **Win rate.** Nothing here knows what a price increase does to close rates. Win rate and sales
   cycle against discount by segment would show where extra discount stops winning deals.
4. **CRM.** The rules run on one deal at a time in the app, not on live Salesforce quotes.

Also simplified: one input and output mix and cache hit rate per deal, churn as an expected value
with no variance, undiscounted lifetime value, breakevens that move one term at a time and no
revenue recognition timing for prepaid commitments.

## Recovery check

`tests/test_recovery.py` plants cases with known answers. Margin at very high usage converges to
the ceiling formula. Usage priced exactly at the floor earns exactly target margin. The maximum
discount for 75% margin lands on 75%. A hand-built deal with no caching costs what the arithmetic
says. Passing shows the formulas are wired correctly, nothing more.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                          # 60 tests
python scripts/compare_rules.py    # the discount-rule comparison
streamlit run app.py               # the app
```

`python scripts/build_diagrams.py --png` rebuilds the diagrams from the model.

## What is in the repo

```
app.py                  Streamlit app (display only)
model/tiers.py          Deal terms and pricing
model/economics.py      Inference cost, gross margin, approval rules, proposed changes, cohort, memo
model/comparison.py     Comparison with a discount-only approval rule
model/commit.py         Prepaid commitments: drawdown, breakage, true-up
model/ramp.py           Multi-year ramps and price locks
model/packaging.py      Tiers, price fences, usage a seat price can support
model/sensitivity.py    Discount, usage and caching grids
model/benchmarks.py     Public list prices at the deal's usage mix
scenarios/              Three synthetic sample deals
data/benchmarks.json    Public list prices with sources and the date checked
docs/                   Pricing memo, methodology, assumptions, architecture, sample approval memo
scripts/                Comparison and diagram scripts
tests/                  Tests by module, including recovery checks and a headless run of the app
```

Author: Sebastian Quadrat. License: MIT.
