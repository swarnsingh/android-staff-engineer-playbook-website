# Source sync ledger for PR 88

- Website base: `0ce4f06f8729a36bfc4e9abbb0b7affeef9f7a43`.
- Previous source sync: `88997b3342b3dd08f574e52a3c14af8f60e1b48f`.
- Source target: `6a6dc1a58e4c31438c1c2453f805d0565e1d2adb` (merged source PR #88).

All 302 public paths match the pinned source bytes. 30 existing chapters changed and 272 paths already matched. The public inventory and support files are unchanged. The source repository was read-only. Website-only text, controls, and figures are separate from this mirror.

| Refreshed chapter | SHA-256 |
| --- | --- |
| `android/compose/custom-layout-measurement.md` | `a4d0915edc3ca2c3216716b32bd11b6e50aa66c6a43595765fcfac047d145a5b` |
| `android/concurrency/shared-flow-and-state-flow.md` | `be04a0f43231836bb40056b8be9c5d1b76a5f75d7b690af3489f747d7d880ef4` |
| `android/data-and-di/hilt-vs-koin-vs-manual-di.md` | `3355f67c8e7314a0ecaef7a73fcadec1870230efe045692577a6f133478cc862` |
| `android/data-and-di/paging.md` | `205f1a47a4cab2940585b0afd1fade78e6317eae55c6a82a825f499675ee2a28` |
| `android/data-and-di/repository-source-of-truth.md` | `0d19e88d1f4c6e4d864d026db3685a13c970717dfcf436fe515af7d28e574f59` |
| `android/data-and-di/room-vs-datastore.md` | `2c1cead5e811f914f37c34a86805ef6f530a08c86ad8b41b3475c3b439a910fb` |
| `android/kotlin-multiplatform/ecosystem/dependency-injection.md` | `ae4f01e475d796b03bfab7920621c7c7567d9f9645e36417a2773166f948f690` |
| `android/kotlin-multiplatform/ecosystem/networking-with-ktor.md` | `6b8f36a14befdadafa7528c69e8e818f64a736f580cf8184f889909ec9f717c4` |
| `android/kotlin-multiplatform/ecosystem/persistence.md` | `ad9c6816d916c5f8b34d3e0753334b915b5580020cdb384e42a2fe0368805558` |
| `android/kotlin-multiplatform/production/ci-cd-for-kmp.md` | `aeccd320387655af8fad96260b84b5e1da82105d0dc0964a8f1e33159d6908fe` |
| `android/kotlin-multiplatform/ui-sharing/compose-multiplatform.md` | `10bf158d9c62abcd1a9d717d83b123260d1c78b4037fdf0fab075567276aaa77` |
| `android/networking-and-security/ktor-vs-retrofit.md` | `c0485a06f1f429d4b445de03c80e62ac343347f62785620cbff9c2d771542011` |
| `android/os-internals/activitymanager-process-lifecycle.md` | `2911049271966bc3d6ae6c0b84bc4de2ebf4c5f496f91041ea88c54c9fd03eca` |
| `backend-for-mobile/api-design-for-mobile.md` | `e70d585cbd218ece3794d4515fb322e16065999c59b5c77813ca91b07c37c397` |
| `kotlin/language-core/variables.md` | `5af95f6922a1d302ba8b91d01f36176f21a72e4bda5a66652d774e4dceef412c` |
| `mobile-system-design/analytics-sdk.md` | `e30041ed990542aa1e3b032e769295d2a12e0a604425f05800c1625218749600` |
| `mobile-system-design/collaborative-editing.md` | `60cac55754b152f4f28593d9e62f8b028482b17495bdeb3303b999d6d15f7ec0` |
| `mobile-system-design/feature-flags-and-remote-config.md` | `997be01f5594c829ff9366c30c547763c7038ef5899454ea46c63af3b832bea9` |
| `mobile-system-design/file-downloader.md` | `bc876dbfb66a0b853ade6f7efca8706eb9052f62d387b5872ac9c6a344e24f0e` |
| `mobile-system-design/google-maps-location-system.md` | `11e66eeef2e94147efebbf81c033cf04d03415b45bf08a6881bf577670fa8078` |
| `mobile-system-design/offline-sync.md` | `0ca0fe3a2ecf94f766903b5f9a0e571bf4bcb54370eaf9e938e7ff6797c3b6e9` |
| `mobile-system-design/payment-flow.md` | `bcde0d2eb32aabebeb25ca0b5b6e4d47d5ced98428d46d55c3b93a19720ef29c` |
| `mobile-system-design/play-billing-and-subscriptions.md` | `61d8459fc0907ca0528f92ffbf98f54cdeac22cb0784340da895f3925f43427e` |
| `mobile-system-design/ride-hailing.md` | `9fc1e058eea2a41ab99b48edf1c1932f937c7768e958e41597883b04e14d2788` |
| `mobile-system-design/security-and-privacy.md` | `baa7377b1ebc5f7abb160eb7a383f73d906fa4138e74db959b22f9c467d95e6f` |
| `principles/progressive-disclosure.md` | `05f75273488aa6d866f65e1efa9b4065bd50d111fc10ac31ebbb4dd925c2b081` |
| `reference-architectures/merchant-app.md` | `8bb77896987d0184c00ee45d745c6a27f89c6ddd3b0036b8b60f3c735d6c0df7` |
| `release-engineering/16kb-page-sizes.md` | `3b3d067385442e5ce7484094f6b5452ff8727df43ebe979b3463991386fe3829` |
| `security/auth-on-mobile.md` | `5a833f952e16331b1b0f10b4f15b450eccaea8829749931791e2bf7314b85af3` |
| `security/key-management.md` | `6e2f310cd659930e3143227f0a99db3f6551b1e0470079e636ed666272887d0f` |

The 41 source-only paths under `examples-check/` are excluded. They are local fixtures and source harness support.
## Scope boundaries

The public path set comes from the sixteen topic-tree snapshot sections and the three supporting Markdown records. It is compared to the tree at the source merge, before any bytes are written. Each changed file is checked against its previous manifest digest and then read back against the merged source. The manifest updates hashes and provenance for the touched trees, retaining the previous provenance for unaffected trees. Learning Paths, Glossary, and Milestones have no byte changes in this batch. The existing support and link-target records still match the source bytes.

The Android changes cover Compose placement, state and data APIs, KMP integration and release examples, network clients, and durable background work. The Mobile System Design changes cover analytics, collaboration, remote flags, file publishing, navigation, payment creation and entitlement, location permissions, account deletion, and offline sync. The remaining paths affect GraphQL, Kotlin variable examples, progressive disclosure, the merchant blueprint, native release validation, and Keystore guidance.

The snapshot refresh alone does not update reader-owned material. Lesson anchors, questions, timelines, and FigureMap models are checked separately against the changed source examples. The authored stories, control labels, diagram model format, and design-system behavior are kept wherever they still teach the right mechanism. The next website review can use this list to trace any rendered reader discrepancy to its original or teaching layer.
