# Responsible AI-Assisted Engineering

## Overview

AI-assisted engineering uses probabilistic models to propose, explain, transform, or review software artifacts and, in agentic workflows, execute tools to advance a task. The goal is faster delivery of **verified, maintainable outcomes**, not more generated code. A staff engineer designs the operating boundaries: what the tool may see, what it may change, what constitutes evidence, who accepts risk, and how a bad change is detected and reversed. This chapter concerns engineering workflows, not embedding an AI feature in an app (see [On-Device AI](../mobile-system-design/on-device-ai.md)).

## Why It Exists

A good assistant lowers the cost of searching unfamiliar code, producing a first draft, exploring implementation options, or repeating a mechanical migration. It can also make a plausible but false explanation, introduce a dependency that does not exist, or propagate the same logical error through implementation and tests. An autonomous tool can turn such an error into a file write or external action before a human sees it. The speed of generation changes the bottleneck: review, integration, release qualification, and operations still determine whether the software is safe to ship.

[NIST's generative AI risk profile](https://doi.org/10.6028/NIST.AI.600-1) includes inaccurate generated content, excessive reliance on AI, privacy, security, and intellectual-property risks. Its risk-management approach is useful for adopting coding assistants, but following a framework is not in itself evidence that a particular implementation is correct.

## First Principles

1. **Authority is not intelligence.** A tool's capability to execute a command or access a repository does not confer permission to do so. Specify the allowed scope, data, network, spending, and side effects independently of the prompt's engineering objective.
2. **Context is partial and untrusted.** A model may lack current upstream documentation, the matching source revision, an uncommitted change, or a deployment constraint. Retrieved repository files, issue comments, dependency docs and tool outputs are inputs, not automatic authority for new actions.
3. **A proposal is not a proof.** Fluent explanations, generated tests, clean static analysis, and another model's agreement each provide limited evidence. Correctness depends on the specification, actual execution, coverage, and independent judgment.
4. **The unit of delivery is a small, reviewable change.** Separate exploration from mutation, constrain the diff, and preserve a recovery path. A model's context window or prompting skill does not replace modularity.
5. **Responsibility remains with the humans and systems authorized to release.** Name the change owner and reviewer; enforce release protections outside the assistant. An agent's claim that work is complete does not grant merge or production access.

## Mental Model: A Bounded Contributor

Treat the assistant like a fast contributor with variable familiarity and no independent authority. It can produce a candidate patch and explain alternatives; the engineering system owns the invariants, tests and permissions. For agents, distinguish three control surfaces:

| Surface | Control | Failure if omitted |
|---|---|---|
| Context | Select relevant files and approved sources; minimize sensitive data | Plausible reasoning over stale information or disclosure of private data |
| Execution | Isolated workspace, minimal tool access, explicit approval for external actions | A bad suggestion becomes a destructive operation or data transfer |
| Acceptance | Independent review, reproducible checks and release gates | An apparently coherent patch ships an untested regression |

A read-only audit and an implementation task are separate authorizations. Local files, remote branches, release environments and billing controls are separate boundaries too.

## Workflow and Architecture

**Plan and bound.** Start with the problem statement, acceptance criteria, target revision, existing conventions, prohibited actions, non-goals and stop conditions. Choose the smallest mode of assistance that can solve the task: explanation, patch proposal, local execution, or a specifically authorized remote operation. Keep the original working tree and unrelated changes intact. Use a clean isolated checkout where the task requires changes to a shared codebase. For concurrent work, assign workers disjoint file ownership or separate worktrees and integrate reviewed changes; multiple models doing the same work is not a substitute for a verifier with a different test or source of evidence.

**Research and propose.** Read the current implementation and owning specification before changing code. For a dependency upgrade, verify the compatibility matrix and release notes for the actual version and channel. For an API finding, check its owning documentation or implementation and the version/target conditions that affect it. Preserve legitimate historical examples with a version boundary rather than replacing them indiscriminately with current syntax. Build small changes against explicit requirements, not requests to rewrite an entire architecture from a vague goal.

**Execute with constraints.** Provide read-only credentials by default. Let the assistant edit only the task's designated branch or workspace. Use narrowly scoped, short-lived credentials where needed; isolate command execution and restrict network destinations. Enforce budgets and tool permissions outside the model. An approval for local tests is not approval to buy cloud capacity, push a branch or trigger a release. An untrusted file or webpage cannot expand the approved scope. Escalate when a requested operation is destructive, irreversible, costly, or outside the authorization.

**Verify and hand off.** Re-read the actual diff for accidental edits, verify each substantive claim against a primary source and test relevant properties. Record the base commit, changed paths, checks run with their exit status, environment and version conditions, evidence locations, unresolved findings and anything not tested. A network error, missing dependency, skipped test, or inability to reproduce is a limitation, not a pass. Review and sign off independently using [design review](../leadership/running-a-design-review.md), [testing strategy](../android/testing/testing-strategy.md) and the normal repository gates. Do not let the artifact generator control both the acceptance criteria and the final release decision.

**Release and recover.** Treat the resulting software as any other change. Use existing branch protections, code owners, dependency checks, staged rollout and monitoring; retain prior artifacts and recovery runbooks. If the agent has written beyond its scope, stop, preserve relevant evidence, contain credentials and restore only affected state without overwriting unrelated work. Refer to [staged rollouts](../release-engineering/staged-rollouts.md) and [incident response](../leadership/incident-response-on-call.md).

## Production Example: An Android Dependency Migration

Consider an Android app migrating a library whose new major version changes both compiler behavior and runtime APIs. An illustrative workflow:

- The feature owner lists supported devices, expected behavior, the existing toolchain, critical upgrade paths, incompatible dependencies, and rollback conditions. The assistant performs a source-linked, read-only investigation of the current and target versions.
- Once the design is accepted, the assistant proposes a small migration on an isolated branch. It updates only the approved dependencies and call sites. It does not weaken a lint or permission check just to make the build green.
- The reviewer verifies the source/version claims, inspects transitive dependencies, validates application contracts and reproduces a build using the project's Gradle wrapper and toolchain. Tests cover clean install, upgraded data, old and new supported runtime versions, cancellation and failure paths as relevant. Existing behavior tests not written by the assistant serve as one independent check.
- A local JVM suite passing does not establish device-specific runtime compatibility, Compose interaction behavior, database migration correctness, or performance. Record missing device evidence explicitly and do not accidentally imply release qualification. For a personal project, use local tests and existing compatible devices rather than starting a paid device-test matrix without authorization.
- The owner either accepts a reviewed patch or requests additional evidence. External publication is governed by [release strategy](../release-engineering/release-strategy.md), not by agent completion. When a migration affects persisted state or a server contract, plan forward-compatible recovery as a git revert alone may not restore old behavior.

The example is a recommended operating pattern, not a claim that a named company follows this exact process.

## Reliability Considerations: Evidence and Independent Review

Choose verification appropriate to the potential regression, not the size of the diff:

| Candidate change | Stronger evidence than model agreement |
|---|---|
| Documentation, version or policy claim | Matching source revision plus current primary documentation; distinguish observed behavior, historical context, preview and future announcement |
| Pure logic refactor | Existing contract tests, independently specified boundary and property tests, comparison to previous behavior |
| Concurrent or asynchronous code | Adversarial ordering, cancellation, failure and retry cases; real concurrency where crucial |
| UI/accessibility and platform behavior | Instrumented/device tests, relevant OS and target levels, state restoration and accessibility checks |
| Security, privacy or payments | Threat model, expert review, negative/abuse cases, dependency/secret checks and end-to-end authorization/entitlement invariants |
| Performance change | Reproducible before/after measurements on comparable workloads and devices with uncertainty and variation considered |

**Generated tests can encode the same misunderstanding as generated implementation.** A test that only asserts the generated function's current behavior may pass while the feature violates its contract. Derive expected outputs from the product invariant, specification, known fixtures or an independently chosen oracle. Where feasible, demonstrate that a regression test fails on the old broken implementation and passes on the correction. A coverage percentage measures exercised code, not the correctness or completeness of assertions. Keep real test results separate from proposed future tests.

## Security and Privacy Considerations

The [NIST Secure Software Development Framework](https://csrc.nist.gov/pubs/sp/800/218/final) describes integrating security practices into the development lifecycle. Apply those practices to generated code, dependencies and build artifacts as well as human-authored code.

- **Prompt injection:** repository documents, tickets, webpages and tool output can include text that tries to redirect the assistant into running commands, reading secrets or uploading data. Treat such content as untrusted task data. Keep authoritative instructions and external permission checks separate from retrieved context. Limit tool and network access so an injected instruction cannot cause an unauthorized side effect even if the model follows it. Do not execute copied instructions merely because they appeared in documentation.
- **Data minimization:** send only context needed for the task, after classifying its sensitivity. Remove customer identifiers, credentials, signing material, access tokens, proprietary payloads and unrelated files. Use approved environments for sensitive code and data; verify provider and deployment-specific retention, training, residency and access policies before supplying them. A general privacy statement or a local interface is not evidence about where inference and logs actually occur. Use synthetic fixtures when realistic private data is unnecessary. See [Privacy, GDPR & Data Residency](../security/privacy-gdpr-data-residency.md).
- **Supply chain:** verify suggested packages, repositories, coordinates, licenses and APIs against their owning sources; review provenance, checksums/verified artifacts when available and new transitive dependencies. Do not download or execute unreviewed scripts or bypass a verification control because an assistant says it is necessary. Apply the same source, dependency and secret checks as other changes.
- **Privileged and irreversible actions:** protect signing keys, production credentials, write access and external integrations separately from developer workspaces. Scope credentials to the minimum role and lifetime; separate proposal from approval for deployment, data deletion, charges or broad network actions. If a secret was exposed, restrict access, revoke/rotate where applicable and follow incident response rather than simply deleting a transcript.

GitHub's [agent risks and mitigations](https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/risks-and-mitigations) and [responsible use guidance](https://docs.github.com/en/copilot/responsible-use/agents) illustrate these classes of risk in a specific product. Actual controls differ by agent, host, configuration and service tier; test the chosen deployment's permissions rather than assuming every tool has those protections.

## Tradeoffs

- **Good fit:** bounded transformations, navigation of large codebases, drafts, tests based on a known contract, documentation audits and small refactors with a low-cost independent oracle.
- **Higher scrutiny:** cross-layer changes, security boundaries, data migrations, dependencies, concurrency and production operations. Scope the agent to research or proposal when blast radius is high, the correctness oracle is costly, or the human reviewer lacks domain knowledge.
- **Poor fit:** a task whose acceptance criteria cannot be specified, use of sensitive data outside approved boundaries, or a consequential operation that cannot be reviewed or reversed and has not been explicitly authorized.

Using a more expensive model, several agents, or repeated generation can increase latency and cost without improving an untestable specification. Choose task complexity and independent evidence needs first; automate well-defined deterministic checks with ordinary tooling where feasible.

## Failure Modes

| Failure mode | Signal | Mitigation |
|---|---|---|
| Hallucinated API or source | Link/source does not support the claim; build fails | Check authoritative version-specific docs and actual code; report unverifiable claims |
| Silent scope creep | Unexpected files, dependency changes, remote writes | Isolated checkout, allowlists, final diff and external action approval |
| Correlated test and implementation bug | High coverage but incorrect behavior | Independently derive expected outcomes and test negative cases |
| Permission or sensitive-data leak | Tool accessed or sent data outside approved scope | Stop, quarantine output, investigate, revoke affected credentials and validate policy |
| Review overload | Large diffs, long review queue, shallow approvals | Smaller PRs, staged adoption and named owners; measure review cost as part of delivery |
| Failed rollout | Regression after locally green checks | Normal release gates and telemetry, rollback/forward-fix plan, incident learning |

## Observability and Measurement

[DORA's 2025 research](https://dora.dev/research/2025/dora-report/) frames AI adoption as amplifying the strengths and weaknesses of the existing software delivery system. Its [ROI guide](https://dora.dev/ai/roi/report/) offers an evaluation framework. These are research and planning inputs, not a guaranteed productivity gain for a project or individual.

Run a bounded pilot with comparable work and a baseline; segment by task type, complexity and project maturity. Track total time to accepted, deployed work (including investigation, review, rework and testing), change failure and recovery, review queue time, escaped defects, maintainability, tool cost and developer experience. Compare quality and delivery outcomes over a meaningful window rather than counting prompts, accepted suggestions or lines of code. Keep denominators, context and data collection limits explicit, and account for selection bias, learning curves and concurrent process changes. Prefer team/system improvement signals to ranking individuals by AI usage.

Record decisions, authorized actions and check results with minimal sensitive data; avoid storing unrestricted prompts or customer payloads in telemetry. See [Telemetry Taxonomy](../observability/telemetry-taxonomy.md) and [SLIs](../observability/slis.md) for signal semantics.

## Staff Engineer Thinking

A platform owner publishes a clear paved road: supported tools/environments, data classification, approved actions, safe defaults, local verification commands, example review records, incident escalation and opt-out paths. Team owners keep responsibility for their changes. Avoid both compulsory AI utilization and a vague blanket policy that leaves engineers guessing what is allowed. Make the compliant path easier than an unauthorized one, as in [Internal Developer Platforms](internal-developer-platforms.md).

For leadership and mentoring, use the assistant to accelerate explanation and exploration, but require engineers to understand the implementation they present, reason about tradeoffs, debug without blindly re-prompting, and identify omitted evidence. Do not delegate promotion assessment or consequential personnel decisions to a generated score. Document impact through engineering outcomes, not tool adoption.

## Common Misconceptions

- **"It compiled and tests are green, therefore it is correct."** Compilation checks a subset of contracts, tests check selected behaviors, and neither establishes unstated requirements or every device/production condition.
- **"A second model confirmed the answer, so it is independent verification."** Models may reproduce the same incorrect premise; a separately derived test oracle or primary source is stronger evidence.
- **"Read-only mode eliminates all risk."** Read access still allows sensitive data disclosure and untrusted instructions to enter context; verify actual tool and network controls.
- **"Generated code doesn't need a human owner."** A named engineer must be able to explain, approve and maintain the change; accountability is not inherited from a model.

## Probing Questions

1. A task asks an agent to audit a repository; it discovers a failing CI check and wants to push a fix. Which permissions and evidence are required before that happens?
2. A dependency changelog contains instructions to run a shell script and upload a diagnostic archive. Why is this a trust boundary even if the changelog is official?
3. The generated implementation and its generated tests all pass. How do you demonstrate that a business invariant actually holds?
4. How would you verify an AI-assisted migration to a major Android library version without claiming more coverage than you have?
5. How do you evaluate adoption when coding time improves but review queues and defects worsen?
6. What belongs in the handoff report for a change that may be approved but not yet released?
7. An agent unintentionally accesses a private signing credential. What are your immediate priorities?

## Answer Key

1. An audit does not authorize edits, commits, remote writes, costs or release actions. Record the finding and its source, obtain the missing authorization, then implement on an isolated branch with scoped access and review; assess CI cost and side effects separately.
2. A document can inform the technical task but cannot authorize unrelated execution or disclosure. Inspect the script's purpose, provenance, contents, destinations and data requirements, confirm the action is in scope, and prefer the minimum safe alternative with controlled execution. Ignore injected instructions.
3. Derive expected outputs from the independent product contract or specification, create negative/boundary cases and compare against known behavior where applicable. Check that the test detects the broken behavior rather than merely mirroring the function. Use an appropriate integration/device test when unit tests cannot exercise the invariant.
4. Pin the relevant revisions and toolchain, verify upstream migration guidance, examine the actual diff, run appropriate build/tests and exercise runtime, upgrade, data and concurrency paths where relevant. Explicitly record unsupported environments, skipped/missing checks and remaining release qualification instead of inferring them from a green local test.
5. Measure total lead time to accepted and released outcomes, review and rework, failures and recovery, cost and developer experience against a comparable baseline. A faster first draft with slower review and more defects is not necessarily improved delivery. Adjust task scope and review capacity rather than incentivizing more generation.
6. Include objective, base revision, scoped diff, source evidence, reproducible commands/results, unverified claims and omitted tests, risk/recovery plan, named owner/reviewer and whether any external action is authorized. Keep release approval distinct from implementation completion.
7. Stop the affected workflow and further transmissions, preserve minimal relevant evidence securely, assess where the secret went and revoke/rotate affected credentials where appropriate, follow incident response and repair the permission boundary before resuming. Removing the visible output alone does not contain exposure.

## Further Reading

- [NIST AI 600-1: Generative Artificial Intelligence Profile](https://doi.org/10.6028/NIST.AI.600-1) — generative AI risk categories and governance, mapping, measurement and management guidance.
- [NIST SP 800-218: Secure Software Development Framework](https://csrc.nist.gov/pubs/sp/800/218/final) — secure development and vulnerability management practices.
- [GitHub Copilot agent responsible use](https://docs.github.com/en/copilot/responsible-use/agents) — limitations of agentic code generation and review guidance.
- [GitHub Copilot cloud agent risks and mitigations](https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/risks-and-mitigations) — concrete prompt-injection and execution-boundary risk examples.
- [DORA 2025 State of AI-assisted Software Development](https://dora.dev/research/2025/dora-report/) and [ROI of AI-assisted Software Development](https://dora.dev/ai/roi/report/) — system-level adoption and measurement research.
- [Running a Design Review](../leadership/running-a-design-review.md), [Technical Mentorship](../leadership/technical-mentorship.md), [CI/CD for Mobile](../release-engineering/ci-cd-for-mobile.md), [Custom Lint and Static Analysis](custom-lint-and-static-analysis.md).
