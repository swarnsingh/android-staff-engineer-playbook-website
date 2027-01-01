# Staff Engineering Capstones and Assessment

> Reading a chapter is preparation, not evidence that you can do the work. These capstones ask you to apply the playbook in realistic, reviewable situations: make a decision, produce evidence, manage failure, and leave another engineer able to act.

## Canonical Owners

This is an application and assessment chapter. It relies on the existing chapters for the underlying methods:

- [Writing RFCs](../career/writing-rfcs.md), [running a design review](running-a-design-review.md), and [escalation and decision making](escalation-and-decision-making.md).
- [Macrobenchmark and Perfetto](../android/performance/macrobenchmark-and-perfetto.md), [startup](../android/performance/startup.md), [ANRs](../android/performance/anrs.md), and [jank](../android/performance/jank.md).
- [Release strategy](../release-engineering/release-strategy.md), [staged rollouts](../release-engineering/staged-rollouts.md), [kill switches](../release-engineering/kill-switches.md), and [incident response](incident-response-on-call.md).
- [Influence without authority](influence-without-authority.md), [modularization strategies](../android/architecture/modularization-strategies.md), and [library versioning](../platform-engineering/library-versioning.md).
- [SLIs](../observability/slis.md), [SLOs](../observability/slos.md), [error budgets](../observability/error-budgets.md), and [architecture economics](../platform-engineering/architecture-economics.md).
- [AI-assisted engineering](../platform-engineering/ai-assisted-engineering.md) for responsible tool use and review.

## Context: How to Run a Capstone

Use a disposable sample app, a local branch, a mock service, an offline trace or a tabletop exercise. You may substitute an authorized real-world system, but do not change a production setting, launch a rollout, handle live payment credentials, expose personal data, or spend money to finish the assessment. A solitary learner can simulate stakeholder objections; record them as simulated rather than claiming that a team approved or adopted the result.

The scenarios below, all supplied numbers and the grading policy are **proposed teaching exercises**, not measured incidents, organizational targets, or universal promotion criteria. Each capstone may be completed independently or combined into a small portfolio. Begin with a short problem statement, a declared evidence source, constraints and non-goals. Finish with artifacts rather than a polished narrative alone.

## Application: Six Practical Assignments

### 1. Architecture decision and RFC

**Brief:** A mobile order-tracking feature needs to show the last known order state offline, while unreliable connections produce duplicate or out-of-order updates. Two teams disagree over fetching every time versus storing a local projection. The backend is authoritative; the application must not present an outdated status as confirmed.

**Deliverables:**

- An RFC with the user problem, assumptions, invariants, ownership, failure handling, and at least two feasible alternatives. Include a data/control-flow sketch, a narrow API and data-version contract, and a rollback or downgrade plan.
- An example event sequence covering retries, duplicate delivery, ordering and stale data. Give the expected state for each step and test the invariants locally where feasible.
- A review record including objections, changes made in response, unresolved dependencies, who must approve launch and what evidence would reverse the chosen decision.

Use [offline sync](../mobile-system-design/offline-sync.md) and [idempotency](../distributed-systems/idempotency.md) when defining consistency and replay rules. Android's [architecture recommendations](https://developer.android.com/topic/architecture/recommendations) are a starting point for the local application boundaries, not a mandate for a specific storage engine.

**Evidence review:** The reviewer should be able to replay a stale or duplicate event, identify the authoritative state, and predict the user's displayed result. A disagreeing reviewer should be able to find the alternatives and tradeoffs in the RFC, not be asked to trust an architectural preference.

**Anti-answer:** A layer diagram with no invariants, a library comparison without failure semantics, or a claim that an untested migration is reversible.

### 2. Perfetto diagnosis and regression experiment

**Brief:** After the order-tracking screen adds a recommendation panel, median startup appears unchanged but slow launches and scrolling complaints rise. Diagnose the change instead of guessing which library is expensive.

**Deliverables:**

- A reproducibility record: commit/build type, device or emulator, Android version, startup mode, baseline and treatment workload, compilation/profile mode, iteration count and environmental constraints. Keep conditions comparable.
- At least one inspected local or permitted sample Perfetto trace. Annotate the suspect interval using process/thread identity, timestamps and relevant slice or scheduling evidence. If available, include relevant Trace Processor SQL and the output that supports the conclusion. Distinguish time spent running on CPU from time spent waiting or blocked; do not infer causality merely from overlapping events.
- A proposed minimal fix, a test or controlled comparison of before and after with a distribution or repeated observations, and a regression criterion. Report results actually observed, including negative results and confounders.

Use [Android Macrobenchmark](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview) to build a repeatable test and [Perfetto Trace Processor](https://perfetto.dev/docs/analysis/trace-processor) for querying captured events. An emulator is acceptable for learning instrumented traces; it is not evidence that a production device fleet meets a latency target. If a candidate has no runnable target, inspect a permitted trace and submit the measurement plan as a **proposed**, not passed, regression test.

**Evidence review:** A reviewer can open the trace, reproduce the relevant query or locate the slice, follow the suspected critical path and identify a falsifying observation. Separate cold and warm startup, frame timing and time to fully usable content rather than combining them into one score.

**Anti-answer:** A screenshot of a long slice or a single timing value presented as a definitive root cause or production performance improvement.

### 3. Staged-rollout incident leadership

**Brief:** During a simulated 10% rollout, a new version appears to increase crashes on Android 17 in one device cohort. Telemetry is delayed and the backend cannot yet distinguish old and new clients reliably. Some users may already have installed the faulty version.

**Deliverables:**

- A timestamped incident state document with declared impact, known facts, uncertainties, version/cohort denominators and the next update time. Assign command, operations and communications roles, plus an explicit handoff.
- A decision log comparing halt, compatible server-side mitigation and forward fix. Apply the documented release controls to their actual scope: stopping a staged rollout prevents further distribution to users not yet in that rollout, but does not uninstall the faulty version already received. Preserve backwards compatibility and consider the residual affected population.
- A playbook for validation and recovery: guardrails for resumption, telemetry-lag checks, approval and rollback boundaries, a simulated stakeholder update and a blameless follow-up with owned action items and verification criteria.

Use [Play staged rollouts](https://support.google.com/googleplay/android-developer/answer/6346149) and Google's [incident management guidance](https://sre.google/sre-book/managing-incidents/) to constrain decisions. Do not execute a real halt or reset a live flag as part of the exercise.

**Evidence review:** The reviewer can distinguish impact containment from recovery for users already affected; the decision log makes clear who changed what, when to stop expanding the rollout, and what evidence justifies resuming. A simulated conflicting request should be resolved through the declared escalation route.

**Anti-answer:** “Roll back the app to fix everyone's device,” declaring recovery before confirming affected client versions, or changing multiple mitigations at once without ownership and evidence.

### 4. Cross-team migration and influence

**Brief:** Three feature teams rely on a shared navigation or persistence library with incompatible upgrade schedules. One team has an urgent release; another needs a new capability. Design a staged migration with a safe exit for a failing consumer.

**Deliverables:**

- An inventory of current consumers and their constraints, the compatibility boundary, alternatives, dependency direction and a transition plan that supports coexistence where feasible. Include an explicit retirement condition for legacy code.
- A small implementation or API fixture with representative old and new consumers; document source versus binary compatibility and error/state-handling tests. If no real repository is available, build the fixture locally and label the other consumer estimates hypothetical.
- A migration guide, pilot acceptance criteria, support ownership and communication plan. Capture at least one genuine reviewer objection (or clearly labelled role-play), revise the plan, and decide what evidence would permit dropping temporary compatibility.

**Evidence review:** A reviewer can reproduce a known compatible consumer and an incompatible case, identify who owns the migration debt, and understand how to approach a dependency bottleneck without relying on mandate or title.

**Anti-answer:** A big-bang rewrite with no inventory or exit strategy, “all teams agreed” without a review record, or replacing a library merely because a newer architecture exists.

### 5. SLO and architecture economics

**Brief:** A build-platform proposal trades an up-front investment for saved developer time, while the order-tracking feature consumes its reliability budget. Decide how to allocate the next small increment of engineering capacity.

**Deliverables:**

- Define an SLI for a user journey with an explicit eligibility definition, numerator, denominator, window, exclusions and data coverage. For an illustrative 28-day window with 1,000,000 eligible refresh attempts and a 99.5% success objective, the allowed failures are 5,000; 6,000 bad attempts would consume 120% of this budget. Do not confuse this arithmetic with an actual production measurement.
- Write a proposed error-budget policy specifying action thresholds, decision owners, exception criteria, support for fixes, and the next review point. Identify how to monitor coverage and missing or duplicate events.
- Model the investment against alternatives in the same units and period. For example, an illustrative build optimization requiring 80 engineering hours plus 4 maintenance hours per month and saving 12 aggregate engineering hours per month has a simple steady-state payback of 10 months (80 / (12 - 4)), before risk, adoption delays and other costs. Model low/expected/high adoption, recurring costs, opportunity cost, and a stop condition if measured savings fail to materialize. Time saved is not automatically cash saved.
- Produce a decision memo comparing defer, a small pilot and a larger investment. Identify which assumptions are measured, which are estimated, and how to validate the largest drivers locally.

Use Google's [SLO guidance](https://sre.google/workbook/implementing-slos/) and [example error-budget policy](https://sre.google/workbook/error-budget-policy/) as references for a decision framework, not as universal thresholds. All spending and estimates here are illustrative; a personal project can use local checks and actual measured no-cost workflows.

**Evidence review:** A reviewer can recalculate the budget and payback, modify an input, and see when the recommendation changes. They should find an explicit treatment of user harm, error-budget exhaustion, risk and uncertainty rather than ROI as the only decision criterion.

**Anti-answer:** A business case that compares unrelated time windows, assumes every theoretical saving is realized or changes the SLO retrospectively to hide failures.

### 6. Independent change review

**Brief:** A proposed fix for the migration or startup regression is accompanied by confident claims about compatibility and speed. One claim is based on old documentation; a benchmark result omits the build configuration. Review it as if you were the responsible maintainer.

**Deliverables:**

- A claim-to-evidence matrix separating correct, incorrect, uncertain and out-of-scope claims. Link current primary documentation (or versioned source), exact repository revision and file location.
- A small adversarial test or counterexample, with actual command and result. For a platform/API-dependent claim, check the stated Android version, target, release maturity and device scope. Any AI-generated suggestion is a hypothesis until independently validated; disclose tooling limitations and do not upload sensitive artifacts to an unauthorized service.
- A concise merge recommendation with blocking defects, suggested improvements, unresolved limitations, and whether further runtime testing or a second reviewer is needed.

**Evidence review:** Another reviewer can reproduce the counterexample from the checked-out revision. The recommendation does not overclaim based on green static checks, source-only verification or generated summaries.

**Anti-answer:** Approval based on a tool's confidence, irrelevant test results, or treating absence of evidence as proof that a risk does not exist.

## Decisions Made Here: Assessment Rubric

This rubric assesses artifacts, not job title or personality. It is a suggested local assessment design, not a certification, promotion formula or distributed claim of industry consensus. Apply it to each capstone independently.

| Dimension | Observable evidence | Weight |
|---|---|---:|
| Problem framing and tradeoffs | User and system constraints, explicit assumptions, credible alternatives and decision reversibility | 20 |
| Technical correctness and safety | Correct version/target scope, invariants, compatibility, privacy and bounded failure response | 25 |
| Evidence and reproducibility | Revision, environment, source links, actual measurements/test results and limitations; another person can repeat the reasoning | 25 |
| Ownership and operations | Named decision responsibilities, monitoring, recovery, escalation and adoption/maintenance ownership | 20 |
| Communication and review | Clear artifacts, addressed objections, independent review and explicit unresolved questions | 10 |

For each dimension use the same anchored scale:

- **0 — Absent or unsafe:** no usable artifact, critical misconception or unjustified claim.
- **1 — Workable sketch:** direction is understandable, but the reviewer cannot verify major claims or confidently act on the plan.
- **2 — Substantive but incomplete:** main constraints and evidence captured; important edge case, follow-up or ownership remains.
- **3 — Review-ready:** evidence supports the recommendation within declared limits; significant tradeoffs, counterexamples and operational responsibilities addressed.
- **4 — Independently reproducible and decision-ready:** another person has reviewed or reproduced the important evidence, challenged assumptions, and can carry the decision forward without relying on the author.

Multiply each row's rating by its weight divided by four and sum to obtain a score out of 100. For example, a proposed local pass criterion is at least 75/100 with all dimensions rated at least 2. A score of 75 is not a guarantee of competence; adjust the rubric with the reviewer before the assessment. Critical correctness, privacy, safety and integrity defects block a pass irrespective of score. A self-assessed submission without independent review can still be useful practice but cannot claim a rating of 4 for independently verified work.

## Failure Modes and Evidence Hooks

- **Invented measurements or approvals:** identify hypothetical, simulated, sourced and actually observed evidence separately. Keep reproducible artifacts with the revision and command or inputs that generated them.
- **Overly broad technical claims:** list platform/runtime versions, target/API scope and relevant device or deployment assumptions. A passing test on one configuration proves that configuration, not the fleet.
- **False precision:** retain uncertainty, sensitivity ranges and confounders; report the counterexample that would change the decision.
- **Hidden costs or unsafe exercises:** use synthetic data, local development and no-cost tools by default. Prefer a safe tabletop exercise to rehearsing on real users.
- **No reviewer:** report self-assessment as such. Ask a peer to reproduce one observation or challenge one alternative; record the result, revisions, and open issues. For real high-risk work the appropriate technical, security, product or operational owner must review separately.

A portfolio packet can include the RFC and review log, trace artifact and reproduction commands, incident timeline, migration fixture and guide, sensitivity model, and independent review report. A reviewer should be able to start from the commit or synthetic input, run the permitted checks, and identify what remains proposed rather than established. Completing these assignments does not itself establish that somebody operated a production system, led an actual incident, influenced a real organization, or met a company promotion rubric.

## Probing Questions

1. A learner submitted an RFC comparing two state-storage libraries but gave no expected behavior on duplicated events. What evidence would you request before approving the design?
2. One Perfetto trace shows a slow main-thread slice. Why is that insufficient to promise a production latency improvement?
3. What does halting a staged rollout accomplish, and what remains to be done for users already running the affected version?
4. A proposed migration has a successful clean build on the latest shared library. What compatibility evidence is still missing?
5. Why might a proposal with attractive projected engineering-time savings and an exhausted error budget still require a different ordering of investments?
6. Can a high rubric score override an unsupported claim or a privacy breach? What does a self-assessed capstone establish?

## Answer Key

1. Require authoritative-state and ordering invariants, concrete duplicate/stale-event sequences and reproducible expected results, plus failure handling and review of the consuming contract.
2. A time overlap does not prove a bottleneck or causal effect. Reproduce the workload, distinguish scheduling from executing/blocked work, compare baseline and fix in controlled conditions, and disclose coverage and confounders.
3. A staged halt stops further distribution in that rollout but does not revert installed clients. Assess residual users, mitigate compatibly, validate a forward fix or other available recovery path, and monitor before resuming.
4. Old compiled consumers, old/new runtime boundaries, migration tests, coexistence and a retirement or rollback condition; new source compilation alone does not establish binary compatibility or operational readiness.
5. An exhausted budget can represent pressing user impact or policy constraints. Evaluate the risk, escalation rules, time to benefit, costs, and available pilot alternatives rather than prioritizing a single estimated ROI.
6. No. Safety and integrity blockers override numeric results. Self-assessment establishes practice against the declared rubric, not independent verification or demonstrated production responsibility.

## Further Reading

- [Android app architecture recommendations](https://developer.android.com/topic/architecture/recommendations) — state ownership and separation of concerns.
- [Android Macrobenchmark](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview) — repeatable performance instrumentation.
- [Perfetto Trace Processor](https://perfetto.dev/docs/analysis/trace-processor) — queryable trace evidence.
- [Google Play staged rollouts](https://support.google.com/googleplay/android-developer/answer/6346149) — rollout controls and their scope.
- [Google SRE: Managing Incidents](https://sre.google/sre-book/managing-incidents/) and [Incident Response](https://sre.google/workbook/incident-response/) — command, communications, incident documents and handoff.
- [Google SRE: Implementing SLOs](https://sre.google/workbook/implementing-slos/) and [Example Error Budget Policy](https://sre.google/workbook/error-budget-policy/) — objective and policy construction.
