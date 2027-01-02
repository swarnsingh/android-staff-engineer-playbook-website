# Architecture Economics

> Architecture is a way to allocate scarce engineering capacity over time. A design that is elegant, fast, or exceptionally flexible can still be the wrong investment. Staff engineers make the alternatives explicit, connect quality attributes to outcomes, account for ownership and opportunity costs, and revisit the decision when evidence changes.

---

## Why It Exists

"We need to rewrite this app into 100 modules" is a proposal, not a business case. A sound architecture decision explains why that intervention is better than doing nothing, removing the worst dependency, buying an existing solution, or delivering a smaller change first.

Architecture economics is useful precisely because engineering capacity, budget, time to market, and willingness to accept risk are finite. The same change can be worthwhile for a mature product with many teams and wasteful for a small app with uncertain demand. It is also a way to justify invisible work: replacing a fragile release pipeline can create more value than adding another feature if it reliably reduces deployment failures, support effort, and time to recover.

## Historical Context

Software architecture evaluation already had methods for eliciting and comparing competing quality attributes before teams began explicitly scoring architectural investments. The Software Engineering Institute's Architecture Tradeoff Analysis Method (ATAM) evaluates architectural risks and interactions among attributes such as performance, security and modifiability. Its Cost Benefit Analysis Method (CBAM) adds resource constraints, costs, uncertainty and stakeholder-valued benefits to the selection of architectural strategies.

Research by Sullivan and colleagues also applied real-options reasoning to software design, exploring how modularity can preserve opportunities to substitute better implementations later. Modern platform engineering, SRE and FinOps apply related ideas when they evaluate developer capacity, operational risk and cost per useful outcome. None of these methods says a spreadsheet is a substitute for engineering judgment.

---

## First Principles

Start with the **counterfactual**: what is likely to happen without the investment? Include current maintenance and predictable degradation; do not artificially set the cost of doing nothing to zero. Compare feasible alternatives with the same outcome definition, time horizon, constraints and price convention.

| Concept | What to measure |
|---|---|
| Benefit | Incremental change in product outcomes, engineering capacity, incident exposure, operating expense or another stakeholder-valued outcome, compared with the baseline. |
| Total cost of ownership (TCO) | Discovery, implementation, migration, dual running, licenses/compute, developer training, testing, upgrades, security reviews, support, on-call, and eventual retirement or exit. |
| Opportunity cost | The value of the best feasible alternative forgone because the same scarce people, budget or time were allocated here. |
| Cost of delay | Value lost or additional cost incurred by delivering a chosen outcome later. A deadline, seasonal launch or an escalating dependency problem can make delay nonlinear. |
| Option value | The value of retaining the ability, but not the obligation, to take a useful future action when better information arrives. |
| Sunk cost | Already-incurred costs that cannot be recovered. They should not determine the next investment; continuing commitments, switching costs and recoverable assets still matter. |

An internal platform can shift cost from product teams to a central team without reducing total cost. Staff ownership, support demand, peak workloads, adoption, retirement and the cost of the next change belong in the analysis, not merely the platform team's budget.

Keep costs and benefits in consistent units. For example, developer-days released are a capacity measure, not necessarily a payroll saving. They become business benefits only when they can be used for valuable work. Use measured cash flows for cash decisions; use capacity estimates for staffing and planning. Where security, accessibility, legal or reliability requirements are hard constraints, disqualify alternatives that cannot meet them instead of inventing a price for violating them.

## Mental Model

Treat architecture as a portfolio of investments, not a competition for the best abstraction. A modest intervention with fast payback and sound boundaries can fund the next change. A major rewrite can consume that capacity before it delivers anything. A small, well-placed seam that keeps future migration possible can be valuable even if the migration never happens, but the ongoing complexity of maintaining that seam is also a cost.

## Internal Mechanics: A Repeatable Decision Model

1. **Define an outcome and a guardrail.** For example, reduce time from merge to releasable app without worsening crash rate, artifact size, security or availability. State whose workflow is affected and what a successful response looks like.
2. **Establish the baseline.** Sample existing build traces, release incidents, support tickets, upgrade work and team capacity. Attribute costs to a known scope, workload and time window. Distinguish time spent from time blocked.
3. **Compare credible alternatives.** Include no change, a small intervention, an evolutionary migration and a larger replacement or vendor solution when applicable. Record dependencies, irreversible commitments, adoption and rollback costs.
4. **Estimate incremental benefit and cost.** Obtain ranges and assumptions from engineers, finance, product, security and reliability owners as appropriate. Compare over a common horizon; time when a benefit begins matters.
5. **Stress-test the conclusion.** Vary assumptions such as adoption, savings per team, staffing, vendor price, incident exposure, time to migrate and useful lifetime. Do not let a precise-looking score conceal poor evidence. Identify the assumptions worth testing before committing.
6. **Decide and instrument.** Make the owner, expected outcomes, constraints, review date and change/stop conditions explicit in the architecture decision or [RFC](../career/writing-rfcs.md). Measure actual net impact and update forecasts as the project unfolds.

CBAM is a richer method for eliciting and weighting quality-attribute utility and prioritizing strategies under constraints; the simplified process above is a practical decision aid inspired by that work, not its formal scoring procedure. Qualitative or weighted utility comparisons are useful where measurements are not commensurate, but weights must be stated and tested; an ordinal score is not money.

### Expected benefit, payback and uncertainty

For mutually exclusive scenarios, expected net value is the sum of each scenario's probability multiplied by its net value. Scenario probabilities should sum to one. Include correlated outcomes in joint scenarios rather than treating every risk as independent.

For a simple constant benefit stream after migration, payback is the time until cumulative net savings cover the investment. When comparing monetary cash flows across several years, use a consistent time basis and an agreed discount rate: present value of a future net cash flow at time t is that flow divided by (1 + r) raised to t. Add present values and subtract initial outlay to obtain net present value. This is distinct from payback; it includes value after the break-even date. A simple ROI ratio, incremental net benefit divided by incremental investment, likewise does not show time to benefit, absolute value or downside risk.

Expected value is not a promise of a typical result. A migration with positive expected value can still be inappropriate if its worst plausible outcome threatens the release calendar or exhausts the team's capacity. Use explicit downside scenarios, decision gates and hard constraints. Risk probability and impact should be based on evidence where available, and labeled estimates where not.

Do not subtract opportunity cost twice. If two alternatives compete for the same capacity and their net benefits are already compared, that captures their relative forgone value; account separately for a displaced product opportunity only if that value has not been captured. Likewise, in a model that starts benefits only after rollout, do not also subtract the same delayed benefits as a separate delay penalty.

---

## Android Example: Is a Build Platform Worth the Migration?

A multi-team Android project is considering a release-build improvements effort: targeted improvements to convention plugins and task caching, or consolidating release tooling into an internal platform that more teams can use. See [Build Graph Scaling](build-graph-scaling.md) and [Convention Plugins](../android/build-tooling/convention-plugins.md) for implementations.

The figures below are **hypothetical**, in engineer-days of comparable capacity, not observed company outcomes or a cash forecast. Assume a 12-month horizon, steady release volume, full effectiveness after the stated rollout, baseline effort during migration, and no additional benefit after the horizon. Upfront effort includes migration, integration and training; recurring effort includes platform support and maintenance. Ignore discounting in this short capacity-planning example. Assume that each reclaimed day can be productively redeployed.

| Alternative | Upfront effort | Months before savings | Effort per month after rollout | Total first-year effort | Capacity gained vs baseline |
|---|---:|---:|---:|---:|---:|
| No change | 0 | — | 12 | 144 | 0 |
| A: targeted improvement | 18 | 1 | 8 | 18 + 12 + 11 × 8 = 118 | 26 |
| B: platform consolidation | 50 | 3 | 3 | 50 + 3 × 12 + 9 × 3 = 113 | 31 |

At face value B gains five more engineer-days than A, despite taking longer and investing more. The incremental case for B is fragile:

- A saves four days a month after the first month: its simple cumulative payback is about 5.5 months from project start (1 + 18 / 4).
- B saves nine days a month after month three: payback is about 8.6 months (3 + 50 / 9).
- For B to match A in this horizon it must save (50 + 26) / 9, about 8.44 days per post-rollout month. Less than one day of monthly savings lost to support or lower adoption can erase B's lead.
- One extra rollout month costs B nine days of foregone benefit within this fixed horizon. Its capacity gain drops from 31 to 22, below A's 26, even before considering extra implementation effort.
- Suppose there is a 60% chance of B saving nine days per post-rollout month, and a 40% chance of saving seven. The respective net gains are 31 and 13; its probability-weighted gain is 23.8 days (0.6 × 31 + 0.4 × 13), versus 26 for A if A's estimate is certain. These probabilities are illustrative, not measured.

If the platform enables other valuable outcomes, add those explicitly, subject to evidence and non-overlap. If it creates security or compatibility risk, measure that independently. The model does not establish that A is universally better; it identifies the assumptions under which B wins and where a pilot would be useful.

## Tradeoffs

| Decision | Signals supporting it | Hidden costs / counter-signals |
|---|---|---|
| Build | Differentiating behavior, unusual requirements, deep integration, strong internal expertise | On-call, hiring, accessibility, security patches, documentation, lifecycle and migration commitments |
| Buy or adopt | Commodity requirement, usable integration, demonstrated support and fit | Procurement, subscriptions, integration, customization, vendor outage and API changes, data portability, exit cost |
| Reuse or extend | Stable interfaces, shared ownership, overlapping use cases, low incremental cost | Coupling divergent product needs; hidden coordination; support without an owner |
| Retire or simplify | Low-value feature, duplicated abstraction, repeated incompatibility, weak adoption | Deprecation period, migration or export, dependent consumers, reversal plan |

Build versus buy is not a binary: an existing open-source library, a managed service, an internal wrapper or a smaller in-house solution can be alternatives. Evaluate the whole lifetime and the cost of changing direction; an attractive initial price does not guarantee cheap operation.

### Paying for options

A small contract-backed boundary might cost four engineer-days to introduce. Suppose that if a vendor needs replacing within six months (estimated probability 40%), the boundary avoids 15 additional engineer-days of migration work. If the estimates include the relevant implementation differences, expected incremental capacity gained before other costs is 0.4 × 15 − 4 = 2 engineer-days. If maintaining the abstraction adds one day each month for six months, the expected net gain becomes −4 days. Preserving a choice is valuable only when the uncertainty, future benefit, exercise cost and carrying cost justify it.

This simple scenario calculation illustrates the real-options intuition; it is not a general financial option-pricing model. Avoid designing extension points for every imagined future. Prefer [optimize for change](../principles/optimize-for-change.md) and [simplicity](../principles/simplicity.md): a reversible migration, protocol boundary, adapter or time-boxed pilot tied to a concrete uncertain decision.

---

## Failure Modes

- **Comparing an idealized replacement to today's real system.** Include deployment, integration, support, learning and replacement costs for both options. Demand a viable counterfactual rather than a straw man.
- **Equating activity with outcomes.** Module count, lines deleted, automation coverage and average build time are intermediate signals, not proof of value. Ask whether release latency, developer time actually reclaimed or incidents improved.
- **Overvaluing scale by assuming universal adoption.** Incentives, inter-team dependencies and migration capacity determine realized leverage. Estimate adoption by cohort and subtract onboarding/support effort.
- **Ignoring dual-running and exit cost.** New and old stacks may both need incident handling, testing, upgrades and support while migration proceeds; set explicit removal criteria for the old path.
- **A confident estimate with a wide hidden downside.** Surface worst credible consequences. Require a rollback or staged pilot for uncertain or hard-to-reverse decisions.
- **Chasing spent investment.** Compare the remaining cost and benefit from today for continuing, shrinking, changing direction or stopping. Historical spend belongs to the retrospective, not the decision rule.

## Performance, Reliability and Security Considerations

Measure architecture in terms of its actual workload and user impact. Faster builds can unlock extra feedback cycles; startup, package size, memory, network use and offline reliability can affect both product and support outcomes. Cost per build, per successful release, per completed sync or per other useful unit can reveal efficiencies that raw spend hides, but define the denominator and segment data before comparing it.

Reliability above required service objectives can have diminishing returns if it consumes capacity that users would value more elsewhere. SRE uses [service-level objectives](../observability/slos.md) and [error budgets](../observability/error-budgets.md) to make that tradeoff explicit. Do not use this principle to waive required safety, security or regulatory controls; those are constraints, and residual risks need owners and approval. Automation should reduce repetitive operational effort rather than merely transfer it to another team.

## Observability: Evidence After the Decision

Establish a baseline with a known workload mix and period before implementation. During rollout, measure comparable cohorts where possible, separating changes in team size, release frequency or toolchain from the effect of the architecture.

| Hypothesis | Outcome | Guardrail / countermetric |
|---|---|---|
| Build graph changes release developer capacity | Median and tail time from edit to useful feedback; attributable blocked engineer time | Build failures, cache misses, new support requests |
| Release tooling reduces operational work | Manual steps and recorded intervention time per successful release | Change failures, rollback/recovery time, risk controls |
| A vendor reduces operational overhead | Fully loaded operating cost per agreed business unit | Critical incidents, support responsiveness, contract and exit risk |
| Modular boundary improves modifiability | Lead time for representative cross-boundary changes | Dependency cycles, duplication, version churn |

Use the canonical [metrics](../observability/metrics.md) and [SLO](../observability/slos.md) chapters for instrumentation mechanics. If the actual results miss the break-even threshold, determine whether adoption, implementation cost, attribution or the hypothesis itself was wrong. Mitigate, revise scope, or stop as warranted. Increased release throughput alone does not establish that users received more value.

## Staff Engineer Thinking

Keep a living decision record containing the baseline, alternatives, explicit assumption ranges, validation evidence, stakeholders, ownership and review triggers. For a platform investment, assign steady-state maintenance as deliberately as the migration budget. A reversible experiment is useful when it buys decision-relevant information more cheaply than making a wrong commitment; specify the decision it will inform and what outcome would change your choice.

In a design review, surface who pays and who benefits. A central team's optimization may increase feature-team operational load; a product team may rationally choose a local workaround despite destroying portfolio-wide leverage. Bring those externalities into the comparison and agree on ownership. See [Internal Developer Platforms](internal-developer-platforms.md), [Running a Design Review](../leadership/running-a-design-review.md) and [Escalation and Decision Making](../leadership/escalation-and-decision-making.md).

## Common Misconceptions

- **"The highest ROI ratio always wins."** A portfolio has absolute value, sequencing, resource constraints and downside exposure; a ratio alone cannot settle it.
- **"Developer-days saved are cash savings."** Reclaimed capacity is a claim about redeployment, not automatically reduced expenditure.
- **"Good architecture pays off eventually."** Not necessarily. The product may be retired, adoption may not materialize, or the useful lifetime may be shorter than payback.
- **"Our rewrite has to continue because we already spent six months."** Remaining investment and the best alternative now matter; sunk spend does not make an option attractive.
- **"An abstraction always buys option value."** Speculative flexibility creates carrying cost. An option needs a credible action, uncertainty, a useful payoff and acceptable exercise cost.

---

## Probing Questions

1. Why is "no change" not equivalent to a zero-cost alternative?
2. How do TCO and opportunity cost differ? Give an example where a platform reduces one team's expense but increases total cost.
3. Why are developer-days reclaimed by a faster build not necessarily cash savings?
4. Calculate year-one capacity gained for alternatives A and B in the build-platform example. Which has earlier payback?
5. If B's rollout takes one additional month with the same post-rollout savings, how does that affect the comparison?
6. Under what assumptions does the option-boundary example have negative expected value?
7. How would you choose between a managed service and an internal implementation without penalizing either unfairly?
8. What does expected value omit when considering a low-probability catastrophic outcome?
9. How would a hard security or reliability requirement change an economic evaluation?
10. A migration has already consumed more than half its original budget, but its value forecast has fallen. How do you decide whether to continue?
11. What measurements would establish that an architectural intervention improved developer experience rather than moving costs between teams?

## Answer Key

1. The existing system still incurs support, operational, upgrade, incident and change costs. Estimate those over the same horizon and demand as the proposals; also consider what deteriorates without action.
2. TCO counts lifetime costs of owning an option; opportunity cost concerns the best displaced use of scarce resources. A platform can centralize release work while adding more on-call and migration effort than feature teams previously spent.
3. A day saved has value only if available and redeployed to worthwhile work; a productivity gain does not necessarily reduce payroll, vendor bills or cash expenditure.
4. A costs 118 days versus the baseline's 144, gaining 26 days; B costs 113, gaining 31. A pays back at about 5.5 months, earlier than B at about 8.6 months, given the stated assumptions.
5. One month shifts nine days of B's savings beyond the horizon. B gains 22 days, below A's 26; the conclusion may worsen if migration effort also increases.
6. With a 40% chance of avoiding 15 days of work, the expected gross saving is six. Subtract four days of introduction and six days of maintenance: net −4. Lower replacement probability or smaller avoided work can also eliminate the value.
7. Compare equivalent required outcomes over the same horizon; include integration, licensing, support, upgrade, operational and exit costs and assess ownership/risk. Include a hybrid or existing library if credible.
8. A probability-weighted mean can conceal tail exposure, uncertainty in estimates, non-reversibility and capacity or cash constraints. Analyze downside scenarios and guardrails separately.
9. Treat mandatory thresholds as constraints before optimizing among feasible alternatives. For improvements beyond the required objective, compare benefits and opportunity costs and use accepted risk and error-budget policies.
10. Re-estimate incremental costs and benefits for finishing, reducing scope, switching or stopping. Include remaining commitments, cleanup and migration costs; ignore unrecoverable past spend in the forward decision.
11. Sample comparable pre- and post-change cohorts; track time to useful feedback, actual blocked time, support and maintenance by team, adoption and quality guardrails. Compare to the counterfactual and update the model, not just the platform dashboard.

---

## Further Reading

- [Internal developer platforms](internal-developer-platforms.md) — platform investments, adoption and ownership.
- [Build graph scaling](build-graph-scaling.md) — an engineering feedback-loop application.
- [Writing RFCs](../career/writing-rfcs.md) — documenting options and rationale.
- [Service-level objectives](../observability/slos.md) — measuring acceptable reliability.
- [SEI: Architecture Tradeoff Analysis Method](https://sei.cmu.edu/library/the-architecture-tradeoff-analysis-method/) — evaluation of interacting quality attributes.
- [SEI: Using Economic Considerations to Choose Among Architecture Design Alternatives](https://www.sei.cmu.edu/library/using-economic-considerations-to-choose-among-architecture-design-alternatives/) — original CBAM technical report and case study.
- [SEI: Cost Benefit Analysis Method](https://www.sei.cmu.edu/library/cost-benefit-analysis-method-cbam/) — costs, risks and limited resource decisions.
- [Sullivan et al.: The Structure and Value of Modularity in Software Design](https://doi.org/10.1145/503209.503224) — original research applying real options to software modularity.
- [Google SRE: Embracing Risk](https://sre.google/sre-book/embracing-risk/) — reliability costs and opportunity costs.
- [Google SRE: Eliminating Toil](https://sre.google/sre-book/eliminating-toil/) — operational effort and engineering leverage.
- [FinOps Foundation: Unit Economics](https://framework.finops.org/framework/capabilities/unit-economics/) — cost and value measures per unit of useful outcome.
