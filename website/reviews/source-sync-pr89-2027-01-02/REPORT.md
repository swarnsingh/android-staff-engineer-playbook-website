# Reader sync for source PR #89

## Scope

Starts from website main `d526422` and brings in source PR #89, merged as `2cbc8b29cc0269e4571afc8a1a30cf65a92291cc`. That change makes eight link labels match the places they open. The owner asked for it after the destination checks listed these links as unclear.

Eight chapters changed, one sentence or list entry each. They were copied byte for byte from the merged source, and all 304 Markdown hashes recorded in `source-snapshot.json` match that commit. No lesson addition, diagram, style, script or template changed.

| Chapter | New link text | Opens |
|---|---|---|
| SSE vs WebSockets | The Battery Cost of WebSockets | Same section as before; the sentence now says it holds the default socket lifecycle and FCM fallback |
| Value classes | binary compatibility | "Compatibility Is Multidimensional", which lists a changed JVM method descriptor as a binary break |
| Writing RFCs | Play stability metrics and thresholds | Same section as before |
| Crash-rate gating | Play stability metrics and thresholds | Same section as before |
| Release strategy | Play stability metrics and thresholds | Same section as before |
| Push notifications | Chat Messaging: Local Storage | Same section as before; the sentence now names the sign-out flow |
| Backend for Mobile | Transport Protocols (HTTP/2, HTTP/3, gRPC) | Same chapter, now under its own title |
| Architecture economics | service-level objectives; error budgets | Two links, one to each chapter |

## Link mapping

The new labels were added to `website/content/link-destinations.json` after reading each sentence and its target section. The two Architecture economics labels and the Transport Protocols title already had entries. All eight entries under `review` are removed, so no link waits for a decision any more.

## Validation

- Figures: 268 original and 197 teaching models, no problems.
- Frames: 283 pages at 1440 px and 375 px, no problems.
- Local CI: 135 website tests, 33 docs tests, 74 Java examples, the docs check and 18 script syntax checks passed.
- Static preservation: 36,623 original units in order across 299 pages, with 22 tampering cases detected.
- Six browser audits: 299 pages, 8,964 code checks and 1,763 question-and-answer pairs; Binder 560, motion 13, refinement 69, UX 278 and tampering 31. All passed.
- Destinations: all 12,833 internal links lead where the reviewed mapping says. None waits for review and none is unreviewed. There is one link more than before, because Architecture economics now has two.
- `navigation.json` and `destinations.json` hold the results of the two link checks in Chrome.

## Compared with the published site

The build was compared file by file with the published build of `d526422`, leaving out the version number in script and style addresses. Of 666 files, 656 are the same. The other ten are the eight chapters above, each with one changed line, and the two coverage records `original-units.json` and `pages.json`.

## Limits

Chrome only, without a manual phone review. External links were not checked. Kotlin compilation evidence is carried forward for the Engineering Fundamentals fragments, which did not change.
