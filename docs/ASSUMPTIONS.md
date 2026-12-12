### Assumptions and sources

The deals in the presets are synthetic. Model and product prices are public list prices. Policy thresholds are my own judgment calls, set to typical enterprise software ranges. Nothing here comes from any company's internal data.

#### Inference cost

| Assumption | Value in presets | Basis |
|---|---|---|
| Frontier model list price | $2.00 input / $10.00 output per M tokens (coding); $4.00 / $20.00 (vertical) | Claude Sonnet 5.5 and Opus 5.5 list prices; OpenAI gpt-6.2-sol is also $2.00 / $10.00. [Anthropic pricing](https://platform.claude.com/en/docs/about-claude/pricing), [OpenAI pricing](https://developers.openai.com/api/docs/pricing) |
| Small model list price | $0.10 input / $0.50 output per M tokens | Claude Haiku 5.5 (prompts up to 100K tokens) and OpenAI gpt-6-luna. Same sources. |
| Cache read discount | 95% (cache reads at 0.05x input) | Sonnet 5.5 and Opus 5.5 cache-hit pricing. Haiku 5.5 and some OpenAI models use 0.10x. Cache writes are not modeled. |
| Prompt cache hit rate | 80% coding, 50% vertical, 40% API | Assumption. Coding agents resend large repository context, which keeps hit rates high. Document workflows vary more. |
| Input / output token share | 85% / 15% | Assumption for context-heavy workloads. Agentic workloads with long generations run higher output share. |
| Share routed to small model | 20% coding, 25% vertical, 0% API | Assumption. A model provider does not choose the model for its API customers, so routing starts at zero. The slider shows the mix effect. |
| Model provider small-model serving cost | $0.04 input / $0.20 output per M tokens | Assumption, about 40% of small-model list price. |
| Model provider serving cost | $0.40 input / $2.00 output per M tokens | Assumption for owned GPU capacity at good utilization, roughly 20% of list. Not a disclosed figure. |
| Annual inference cost deflation | 30% to 35% | Assumption consistent with the decline in list price per unit of capability across recent model generations. |

#### Seat and contract prices

| Assumption | Value in presets | Basis |
|---|---|---|
| Coding seat list price | $40 per seat per month | Between Copilot Enterprise ($39) and Cursor Teams monthly billing ($40 Standard). [Cursor Teams pricing](https://cursor.com/blog/teams-pricing-june-2026), [GitHub Copilot plans](https://docs.github.com/en/copilot/concepts/billing/organizations-and-enterprises) |
| Coding tier ladder | $24 / $40 / $60 | Assumption shaped like public good / better / best ladders: Copilot Business $19 to Enterprise $39; Cursor Standard $32 to Premium $96 (annual). |
| Vertical seat list price | $180 per seat per month | Assumption. Professional-services AI tools sell at a premium to horizontal tools; public list prices are rarely published. |
| API commit discount | 25% on a synthetic $1.44M annual commit | Assumption. Volume discounts on prepaid commits are standard practice; providers do not publish discount schedules. |

#### Policy thresholds

| Threshold | Value | Rationale |
|---|---|---|
| Target gross margin | 75% | Mature application software runs near 75% to 80%. AI-native companies report margins about 5 points below SaaS peers ([High Alpha and Growth Unhinged 2025 SaaS Benchmarks](https://kylepoyar.substack.com/p/2025-saas-benchmarks-report)), so 75% is a target to manage toward. |
| Gross margin floor | 65% | Below this, the deal dilutes company gross margin enough to need finance sign-off. |
| Standard discount authority | 20% (12 months), 25% (24 months), 30% (36 months) | Assumption. Longer committed terms earn more authority. |
| Exception discount authority | 35% (12 months), plus the same term allowance | Assumption. |
| CAC payback | 14 months standard, 24 months escalation | Assumption. Enterprise software payback on a gross-profit basis commonly runs 12 to 24 months. |
| Support and SE load | 3% to 6% of ACV | Assumption. Higher for vertical products with heavier onboarding. |

#### What is not modeled

Cache write premiums, batch discounts, regional pricing multipliers, revenue recognition timing for prepaid commits, sales commissions and variance in usage across users. See Limitations in the README.

List prices were checked on 2026-12-06. Providers change prices often; verify before citing.
