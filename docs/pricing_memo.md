# Pricing memo: protecting gross margin on AI contracts

**To:** CFO &nbsp; **From:** Strategy and Operations &nbsp; **Date:** December 2026
**Basis:** the method in this repo, which applies to per-seat, usage-based, prepaid commitment and
hybrid contracts. The sample deals in the app are synthetic.

## Recommendation

1. **Add an overage floor to deal approval.** The net overage price per unit must be at least
   inference cost per unit / (1 - support cost share - target margin). Below that floor, each
   additional unit of usage lowers the deal's gross margin.
2. **Size included usage to what the seat price supports.** Each net seat price supports a usage
   level at which the deal still meets target margin. Include usage up to that level and meter
   everything above it.
3. **Trade discount for term.** Standard discount authority increases with contract term (for
   example 20% at 12 months, 25% at 24 and 30% at 36). Offer a price lock before additional
   discount.
4. **For usage commitments, reduce the included pool before the discount.** The customer keeps the
   negotiated headline rate and the effective unit price rises.

## The problem

Per-seat revenue is fixed and discounted at signature. Inference cost scales with usage. Usage
concentrates in a minority of heavy users. The engine reports which of three margin profiles
applies to each deal:

- **Per-seat pricing only:** gross margin declines linearly with usage and can turn negative.
- **Overage priced below the floor:** gross margin converges to a ceiling below target. A discount
  change cannot reach target. The overage price or the seat price has to move.
- **Overage priced at or above the floor:** gross margin holds at or above target as usage grows.

## Evidence

On 2,430 synthetic deals, approval by discount authority alone passed deals that missed the 75%
margin target 43.7% of the time. Capping the discount fixed 11.6% of the deals outside policy; the
engine's recommended changes fixed 83.3%. Every remaining case was a CAC payback breach, which the
recommended changes do not target. The cost is price: the median net price rose 13.4% under the engine's
changes. Win rate is not modeled.

## Changes to the approval process

| Step | Current | Proposed |
|---|---|---|
| Quote | Discount tested against authority | Inference cost, margin at 1x to 4x forecast usage and CAC payback shown on the quote |
| Approval | Set by discount size | Set by the most severe of four rules: gross margin, discount, payback and the overage floor |
| Exceptions | Approved or rejected | The sales rep receives standard changes that clear the margin, discount and overage rules |

Routing a share of traffic to lower-cost models raises margin without a price change and belongs
in the same review.

## Risks

- **Win rate.** Higher seat prices may exceed public competitor list prices. Position the price on
  included usage and enterprise controls. Keep a lower tier without pooled usage.
- **Overage resistance.** Buyers resist uncapped bills. Offer prepaid usage credits at a discount
  to the overage price; the engine shows the margin cost and the expected breakage.
- **Declining inference cost.** Model prices fall each year. Multi-year overage rate locks give
  that saving to the vendor; expect buyers to ask for step-downs at renewal.

## Decisions requested

1. Approve the overage floor as a deal approval rule.
2. Approve the discount schedule by contract term.
3. Approve sizing included usage to the margin-safe level in new packaging.
