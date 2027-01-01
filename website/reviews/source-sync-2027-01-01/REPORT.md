# Website sync for source PRs #86 and #87

The website branch starts from `a40f92f67e5284b724f52bf8ba113fcc613a6980`. The public source snapshot is pinned to `88997b3342b3dd08f574e52a3c14af8f60e1b48f`. See the [source sync ledger](SOURCE-LEDGER.md) for every included path, exclusions and commit coverage.

- Verified the exact bytes of 302 public Markdown files. Refreshed 14 chapters, Learning Paths and Milestones. The other 286 files already matched. The tracked topic file inventory is unchanged. The build now also checks the three supporting Markdown hashes.
- Redrew both idempotency figures for the atomic claim and replay protocol. Updated the offline sync walkthrough and the graph lesson’s explanation of nodes blocked by a cycle. [PostgreSQL transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html#XACT-READ-COMMITTED), [unique-index checks](https://www.postgresql.org/docs/current/index-unique-checks.html), [WorkManager backoff](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work#retry_backoff), [Python graphlib](https://docs.python.org/3/library/graphlib.html).
- The new WorkManager example preserves cancellation before handling HTTP, I/O and other exceptions. The completion gate checks the new catch chain while retaining the historical correction record. The expected Android and Kotlin Q&A inventory grows by three. [Android coroutine best practices](https://developer.android.com/kotlin/coroutines/coroutines-best-practices#watch-out-for-exceptions).

## Local checks

- Build verified 303 snapshot and link-target records, preserved 36,580 original units in order across 299 pages, and detected all 22 preservation tampering fixtures.
- Figure validation passed for 268 original and 197 teaching models. Layout audits passed on 283 lessons at 1440 px and 375 px. At 375 px, 112 figures, 136 relationship maps and 21 scenes used labelled local scrolling.
- Chromium verified all 16 version labels across six lessons at both widths, including one label nested in a list. Each label remained visible, inside the reading column and adjacent to its code example.
- Local CI passed 103 website tests, 33 docs tests, 74 Java examples, the docs check and 16 browser-script syntax checks.
- All six browser audits passed. Preservation covered 299 pages, 8,956 code checks and 1,763 Q&A pairs. Binder passed 560 checks, motion 13, refinement 69, UX 278 and Q&A tampering 31.
- Audit readiness passed all four browser cases, including controlled missing assets and source identity failures.
- The publication gate passed on the published URL layout. Navigation checked 301 pages, 4,874 in-page targets, 163 clicks, 726 bar samples, 36 Focus checks and 194 formula renderings with zero problems.
- Checked the 21 new external URLs in the mirrored chapters. Twenty responded directly. The remaining page blocked the command-line probe and its documentation loaded via the browser fetch. [RabbitMQ Reliability Guide](https://www.rabbitmq.com/docs/reliability).

## Limits

The phone evidence is automated Chromium coverage. This batch used no manual phone review. The consolidated manual review remains separate under the website review rule. These checks cover source preservation and rendered examples. They did not run the source Android example project, Retrofit calls or real-device tests.

Two existing source links still land on pages whose fragments have moved. Rendering uses `#adaptive-refresh-rate` where the destination now uses `#arr`. Localization uses `#rtl` where the relevant heading is now `#SupportLayoutMirroring`. They remain source maintenance items and the website mirrors the merged bytes. [Adaptive refresh rate](https://developer.android.com/about/versions/16/features#arr), [layout mirroring](https://developer.android.com/training/basics/supporting-devices/languages#SupportLayoutMirroring).
