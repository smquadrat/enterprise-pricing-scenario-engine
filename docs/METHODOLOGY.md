# Methodology

Functions in `model/` have no side effects and no randomness.

## Pricing (`model/tiers.py`)

Monthly list = platform fee + seats x seat price + add-ons + overage units x (overage price x multiplier). The contract discount applies to platform and seats. It can also apply to overage and add-ons. Included usage is pooled or per seat. Annual figures are 12x monthly. Blended effective discount = discount dollars / list ACV.

## Unit cost and COGS (`model/economics.py`)

```
cache_factor     = 1 - cache_hit_rate x cache_discount
frontier_unit    = input_share x frontier_input x cache_factor + output_share x frontier_output
small_unit       = input_share x small_input x cache_factor + output_share x small_output
blended_unit     = (1 - routed_share) x frontier_unit + routed_share x small_unit
inference COGS   = forecast units x blended_unit x 12
total COGS       = inference + fixed infra + support/SE % x net ACV + onboarding / term years
```

## Breakeven and the overage floor

With volume costs V (inference, infra, onboarding) and support load s, gross margin is 1 - s - V/R. Net ACV at target t is R* = V / (1 - s - t). Each single lever (discount, seat price, overage multiplier, included pool) solves for the input that reaches R* with everything else fixed.

The overage floor, blended_unit / (1 - s - t), is the lowest net overage price at which an extra unit earns target margin. When overage is priced at rate r, margin converges to 1 - s - blended_unit / r as usage grows.

## Recommended fix

A fixed sequence in negotiating order, not a search for the smallest change:

1. Pull the discount back to the standard limit for the term.
2. Raise the overage multiplier to the overage floor (rounded up to 0.05x).
3. Close any remaining gap with seat price (rounded up to $1). Usage commits with no seats shrink the included pool instead (rounded down to 100 units) and then re-price any new overage at the floor.

The revised terms are then tested against all four rules. The sequence has no lever for CAC payback, so a payback breach can remain; the memo and the app list it as unresolved.

## Guardrails

| Rule | Compliant | Review | Blocked |
|---|---|---|---|
| GM-01 Gross margin | >= 75% | 65% to 75% | < 65% |
| DSC-01 Discount (12 / 24 / 36 months) | <= 20% / 25% / 30% | up to 35% / 40% / 45% | above |
| PAY-01 CAC payback | <= 14 months | 14 to 24 months | > 24 months |
| OVG-01 Net overage rate | >= overage floor | below floor | n/a |

Boundaries are inclusive in the deal's favor. Overall status is the most severe rule.

## Prepaid commit (`model/commit.py`)

The annual commit buys credits at list x (1 - commit discount). Usage draws the balance down monthly; usage past the balance is billed as true-up at the list or commit rate. At each contract-year end, unused credits roll over up to the rollover share and the rest is breakage, recognized as revenue with no serving cost. All credits expire at term end.

## Ramp (`model/ramp.py`)

Seats step up by contract year (for seatless commits, the commit steps up). Usage per seat is constant. With a price lock, year-1 rates hold for the term; without, rates follow list uplift. Effective discount is measured against current list each year.

## Packaging (`model/packaging.py`)

Margin-safe units per seat = net price x (1 - s - t) / blended_unit. A tier whose included pool exceeds this boundary loses margin at full use.

## Cohort (`model/economics.py`)

Year 1 reconciles exactly to the deal P&L. Later years apply logo churn as survival probability, seat expansion at the original discount, price uplift to recurring fees and the overage rate and annual inference cost deflation. Cumulative NRR = Total ARR in year N / year 1. Payback is the month cumulative gross profit covers CAC. LTV:CAC = three-year cumulative gross profit / CAC.

## Comparison with a discount-only rule (`model/comparison.py`)

A fixed grid of 2,430 synthetic deals: the three presets, nine discounts (0% to 40%), six usage levels against the included allowance (0.5x to 4x), five overage prices against the floor (0.6x to 1.5x) and three terms. Each deal is scored twice. The discount-only rule approves a deal when its discount is within the standard limit for the term and fixes an over-limit deal by capping the discount. The engine applies the four rules and the recommended fix. Both results are judged by the same four rules. `python scripts/compare_rules.py` prints the figures. `tests/test_comparison.py` pins them.
