# Reader sync for source PR #88

The website branch is based on `0ce4f06f8729a36bfc4e9abbb0b7affeef9f7a43`. The [source sync ledger](SOURCE-LEDGER.md) records the exact file inventory and the hashes at merged source `6a6dc1a58e4c31438c1c2453f805d0565e1d2adb`. Thirty of the 302 public files were refreshed. The other 272 already matched. Forty-one source-side example and test files stayed outside the website snapshot.

## Reader changes

Twenty-four affected lessons needed revisions to their teaching layer. The other six affected lessons were checked against the new source and their additions still applied. The chapter Markdown serves as the preserved original layer. Reader guides, examples, checkpoints, and captions were edited in their website files, retaining the site's existing labels and behavior. The changes do not add styling, navigation behavior, controls, or layout rules.

- The Android overlap stepper now uses unequal child sizes to show the difference between the space children occupy and the size the row reports. The outbox walkthrough distinguishes a durable write from a worker wakeup that may have been missed. The paging checkpoint explains the mismatch between variable loading and fixed server page geometry. The KMP CI visual distinguishes the test merge's parent, a genuine build input, and the status that branch protection should require.
- The design lessons show the consequences of an out-of-date flag response, a downloaded file that fails verification, and receipt of a payment result before the reader can recover its intent ID. The checkout recap distinguishes an explicit payment action from a status-only resume. The compaction walkthrough follows the selected operations from durable log to replacement snapshot and keeps garbage collection separate. The source snapshot continues to carry the complete code and design details.
- The merchant FigureMap routes pending recovery and existing approval around reader collection. The native release guide separates the linked library's segment boundaries, installed APK alignment, and runtime page-size behavior. Other changes align the reader's GraphQL, Room, request credential, and biometric notes with the corrected chapters.
- Five changed original Mermaid bindings were updated in FigureMap. Original source remains in its disclosure, and additional model captions and relationships were revised where the old explanation would lead readers to a different result.

The Ktor import correction remains retired. Its historical record now has an exact excerpt from the merged source that confirms the required common I/O import despite intervening imports. No overlapping approved correction reapplies text over the 30 refreshed chapters.

## Validation scope

The checks below use the existing local Python, Java, and Chromium toolchains. Source example compilation, provider calls, Android process death, and a full manual phone review are outside this website pass. Automated layout coverage and its limitations are recorded separately from the source branch's example-test evidence. Website PR #39 remains a separate link-validation change. The two batches each carry publication evidence for their own inputs, so after either merges the other needs evidence for the combined state before publication.

- The complete local build verified 303 snapshot and link-target records. Static preservation checked 36,623 original units in order across 299 pages and detected 22 tampering fixtures.
- Figure validation passed for 268 original and 197 teaching models. The 1440 px and 375 px Chromium frame checks each covered 283 lessons and reported zero problems. At 375 px, 113 figures, 136 relationship maps, and 21 scenes used labelled local scrolling.
- Local CI passed 103 website tests, 33 docs tests, 74 exact Java example compilations with behavior checks, the docs gate, and all 16 browser-script syntax checks.
- Browser preservation checked all 299 pages, 8,964 code checks and 1,763 question-and-answer pairs without a page failure. Audit readiness passed four controlled browser startup cases.
- The other five browser audits passed: Binder 560 checks, motion 13, refinement 69, UX 278, and tampering protection 31. Kotlin compilation evidence was carried forward only for the unchanged Engineering Fundamentals fragments. The gate rechecks the recorded fragment and fixture hashes.
- The published-path navigation audit passed for 301 pages, with 4,874 in-page targets, 163 clicks, 726 tab-bar samples, 36 Focus checks, and 194 formula renderings. It reported zero problems.
- The real build passed the publication gate against the refreshed fingerprints and browser evidence.

## Update after website PRs #39 and #41

`main` at `b704797` was merged into this branch. The only conflict was the evidence pointer in `validation.json`; it names this folder again, and the gate recalculated the fingerprints.

- The built site is byte-identical to this branch before the merge (666 files), so the browser audits and frame checks above still describe the published pages. They were not run again.
- The new destination check found no wrong links. It listed four links with three new labels. Each was read in its sentence and added to `website/content/link-destinations.json`: "biometric-bound keys", "durable outbox example" and "offline sync write path".
- Of 12,832 internal links, 12,525 match the mapping and 307 wait for the owner's decision, as on `main`. None is unreviewed.
- The navigation and destination checks and the publication gate passed on the combined content. `navigation.json` and `destinations.json` hold the results.
