# Source sync ledger

| Revision | Commit |
| --- | --- |
| Website base | `a40f92f67e5284b724f52bf8ba113fcc613a6980` |
| Source before PR #86 | `5d1ddda656a078a910e58abdcc5854929e1c6c91` |
| Source PR #86 merge | `cb00e5db64f9141bc2936395693bffc20a7cffaf` |
| Source PR #87 merge and sync target | `88997b3342b3dd08f574e52a3c14af8f60e1b48f` |

Status is **synced for website PR review**. Publication and live-page verification are pending.

## Verification

The three recursive source trees were complete. The 16 public topic trees contain 299 Markdown files, including their indexes. The website base, the snapshot manifest and the target source commit have the same topic file inventory. There are zero topic file additions or deletions in this website sync.

The comparison also covers `glossary.md`, `learning-paths.md` and `milestones.md`. Of the 302 allowed files, 286 already matched the target at the website base. The remaining 16 were fetched as Git blobs, checked against the pinned source tree and copied as raw bytes. After copying, the Git blob IDs for all 302 website files matched the pinned source inventory. Their raw-byte SHA-256 digests are recorded in [the snapshot manifest](../../../source-snapshot.json).

The Crash-Rate Gating link target already matched source main and retains its existing hash and per-file provenance. The milestones link target now records the PR #87 merge and the refreshed digest. The original link-target reference commit remains the historical reference for that record.

| Support Markdown | Website base | SHA-256 at sync target |
| --- | --- | --- |
| `glossary.md` | Already matched | `803e04e27557f111cf041c5feb31fd9f3a17cb67a923e4de58b294574211d19f` |
| `learning-paths.md` | Refreshed | `5cf8a01de99b7e73e0fc5b5f50232cf40569eec9f67e3e0a918b80d4b43838ce` |
| `milestones.md` | Refreshed | `d9ae3db8f33ee9b47b66833766a90fc608af7d63e8f81472a3c5c89be446dd95` |

## Merge coverage

| Source PR | Paths in merge | Public topic Markdown | Support Markdown | Excluded |
| --- | ---: | ---: | ---: | ---: |
| #86 | 95 | 91 | 2 | 2 |
| #87 | 37 | 14 | 1 | 22 |

Of the 91 PR #86 topic paths, 86 already matched and five acquired newer bytes in PR #87. All four topic files added in PR #86 were present on website main. PR #87 added 22 source-only paths. Neither source PR deleted a file. Learning Paths was carried forward from PR #86 in this batch. Milestones takes the newer PR #87 revision. The website copied 14 changed chapters and both changed support files.

### Public paths

The PR columns compare each merge to its source parent. The website column compares the website base to the final source target.

| Path | #86 | #87 | Website |
| --- | --- | --- | --- |
| `android/architecture/fragment.md` | Updated | — | Already matched |
| `android/architecture/navigation.md` | Updated | — | Already matched |
| `android/architecture/process-death-and-state-restoration.md` | — | Updated | Refreshed |
| `android/build-tooling/convention-plugins.md` | Updated | — | Already matched |
| `android/build-tooling/ksp.md` | Updated | — | Already matched |
| `android/compose/adaptive-compose-large-screens.md` | Updated | — | Already matched |
| `android/compose/compose-navigation.md` | Updated | — | Already matched |
| `android/compose/compose-runtime.md` | Updated | — | Already matched |
| `android/compose/side-effects.md` | — | Updated | Refreshed |
| `android/compose/stability.md` | — | Updated | Refreshed |
| `android/concurrency/battery-optimizations.md` | Updated | — | Already matched |
| `android/concurrency/services.md` | Updated | — | Already matched |
| `android/concurrency/shared-flow-and-state-flow.md` | Updated | — | Already matched |
| `android/concurrency/threads-and-looper.md` | Updated | — | Already matched |
| `android/concurrency/workmanager.md` | Superseded by #87 | Updated | Refreshed |
| `android/data-and-di/hilt-vs-koin-vs-manual-di.md` | Updated | — | Already matched |
| `android/data-and-di/paging.md` | Updated | — | Already matched |
| `android/data-and-di/repository-source-of-truth.md` | Updated | — | Already matched |
| `android/data-and-di/room-vs-datastore.md` | Updated | — | Already matched |
| `android/data-and-di/room.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/binary-compatibility-api-evolution.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/ecosystem/dependency-injection.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/ecosystem/libraries-ecosystem.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/ecosystem/persistence.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/foundations/architecture-and-module-boundaries.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/foundations/overview-and-k1-vs-k2.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/production/ci-cd-for-kmp.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/production/concurrency-and-memory.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/shared-domain-boundaries.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/tooling/ios-distribution.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/tooling/swift-interop.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/ui-sharing/compose-multiplatform.md` | Updated | — | Already matched |
| `android/kotlin-multiplatform/ui-sharing/resource-sharing.md` | Updated | — | Already matched |
| `android/media/camerax-capture-architecture.md` | Updated | — | Already matched |
| `android/media/media3-player-architecture.md` | Updated | — | Already matched |
| `android/networking-and-security/device-connectivity-and-location.md` | Updated | — | Already matched |
| `android/networking-and-security/graphql.md` | Updated | — | Already matched |
| `android/os-internals/activitymanager-process-lifecycle.md` | Updated | — | Already matched |
| `android/os-internals/broadcast-receivers.md` | Updated | — | Already matched |
| `android/os-internals/package-manager-installation-classloading.md` | Updated | — | Already matched |
| `android/os-internals/permissions-and-app-ops.md` | Updated | — | Already matched |
| `android/performance/anrs.md` | Superseded by #87 | Updated | Refreshed |
| `android/performance/app-size-and-r8.md` | Updated | — | Already matched |
| `android/performance/jank.md` | Updated | — | Already matched |
| `android/performance/macrobenchmark-and-perfetto.md` | Updated | — | Already matched |
| `android/performance/memory-management-and-leaks.md` | Updated | — | Already matched |
| `android/performance/rendering.md` | Updated | — | Already matched |
| `android/performance/startup.md` | Updated | — | Already matched |
| `android/performance/thermal-low-end-device-strategy.md` | Updated | — | Already matched |
| `android/testing/testing-strategy.md` | Updated | — | Already matched |
| `android/testing/ui-testing.md` | Updated | — | Already matched |
| `android/testing/unit-testing.md` | Updated | — | Already matched |
| `backend-for-mobile/graphql-vs-rest.md` | Updated | — | Already matched |
| `career.md` | Updated | — | Already matched |
| `career/performance-reviews-and-promotion.md` | Updated | — | Already matched |
| `career/technical-leadership.md` | Updated | — | Already matched |
| `computer-science/graphs.md` | — | Updated | Refreshed |
| `distributed-systems/idempotency.md` | — | Updated | Refreshed |
| `engineering-fundamentals/sync-vs-async.md` | — | Updated | Refreshed |
| `kotlin.md` | Updated | — | Already matched |
| `kotlin/coroutines-and-flow/coroutines.md` | — | Updated | Refreshed |
| `kotlin/language-core/data-classes.md` | Updated | — | Already matched |
| `kotlin/language-core/extensions.md` | Updated | — | Already matched |
| `kotlin/language-core/functions.md` | Updated | — | Already matched |
| `kotlin/language-core/value-classes.md` | Updated | — | Already matched |
| `kotlin/language-core/variables.md` | — | Updated | Refreshed |
| `kotlin/version-updates/kotlin-2-4-update.md` | Updated | — | Already matched |
| `kotlin/version-updates/kotlin-2-5-update.md` | Added, then updated by #87 | Updated | Refreshed |
| `leadership.md` | Updated | — | Already matched |
| `leadership/running-a-design-review.md` | Updated | — | Already matched |
| `leadership/staff-engineering-capstones.md` | Added | — | Already matched |
| `leadership/technical-mentorship.md` | Updated | — | Already matched |
| `learning-paths.md` | Updated | — | Refreshed |
| `milestones.md` | Superseded by #87 | Updated | Refreshed |
| `mobile-system-design/app-startup.md` | Updated | — | Already matched |
| `mobile-system-design/chat-messaging.md` | Updated | — | Already matched |
| `mobile-system-design/design-framework.md` | Updated | — | Already matched |
| `mobile-system-design/news-feed.md` | Updated | — | Already matched |
| `mobile-system-design/notification-system.md` | Updated | — | Already matched |
| `mobile-system-design/offline-sync.md` | Superseded by #87 | Updated | Refreshed |
| `mobile-system-design/on-device-ai.md` | Updated | — | Already matched |
| `mobile-system-design/play-billing-and-subscriptions.md` | Updated | — | Already matched |
| `mobile-system-design/push-notifications.md` | Updated | — | Already matched |
| `mobile-system-design/stock-trading-app.md` | Updated | — | Already matched |
| `observability/error-budgets.md` | — | Updated | Refreshed |
| `platform-engineering.md` | Updated | — | Already matched |
| `platform-engineering/ai-assisted-engineering.md` | Added | — | Already matched |
| `platform-engineering/architecture-economics.md` | Added | — | Already matched |
| `platform-engineering/internal-developer-platforms.md` | Updated | — | Already matched |
| `platform-engineering/library-versioning.md` | Updated | — | Already matched |
| `release-engineering/16kb-page-sizes.md` | Updated | — | Already matched |
| `release-engineering/android-developer-verification.md` | Updated | — | Already matched |
| `release-engineering/android-platform-compatibility.md` | Updated | — | Already matched |
| `release-engineering/app-bundles.md` | Updated | — | Already matched |
| `release-engineering/ci-cd-for-mobile.md` | Updated | — | Already matched |
| `release-engineering/code-signing.md` | Updated | — | Already matched |
| `release-engineering/release-strategy.md` | Updated | — | Already matched |
| `release-engineering/staged-rollouts.md` | Updated | — | Already matched |
| `security/attestation.md` | Updated | — | Already matched |
| `security/certificate-pinning.md` | Superseded by #87 | Updated | Refreshed |
| `security/key-management.md` | Updated | — | Already matched |
| `security/privacy-sandbox.md` | Updated | — | Already matched |

### Source-only paths

| Source PR | Count | Disposition |
| --- | ---: | --- |
| #86 | 1 | `.github/workflows/quality.yml` is source CI. The website owns its workflow. |
| #86 | 1 | `CONTRIBUTING.md` is source contributor guidance. The website owns its contributor guidance. |
| #87 | 21 | `examples-check/` is the source example verification project, including its build, tests and support files. |
| #87 | 1 | `.github/website-sync-ledger.md` coordinates source work. This website ledger records the public sync. |

Website repository guidance and landing documentation are outside the snapshot allowlist.

### Source commit coverage

These are path touches per source commit. A path can occur in multiple commits. The merge inventory above is the net change after subsequent commits.

| Source PR | Commit | Public paths touched | Source-only paths touched |
| --- | --- | ---: | ---: |
| #86 | `d437e75e41d9d7a181f22b0a3c6178d1cf9b056a` | 18 | 1 |
| #86 | `2a86740312b7339df63a4ab5ab8f9d657cdf9754` | 34 | 0 |
| #86 | `86eff0b8b45ccb4c7fdff6b03c1e8d7282ec0cde` | 47 | 1 |
| #86 | `16d75bf4abe5a5aa4b1cb4e47357ec9211ab97bb` | 13 | 1 |
| #86 | `53c19135b4173a7a24554bfa31664ff4f1591b1a` | 26 | 0 |
| #86 | `8874eaa9bf1ad55b2cb0134deddd208660b1247b` | 3 | 0 |
| #86 | `38a8644c5231de425c5d651c4436202f533942cb` | 1 | 0 |
| #86 | `b2614c58c41800cea3ddba240620da8d0ba3b62e` | 1 | 0 |
| #87 | `33e38d838192105b3f390d19c8d250b85853ba00` | 15 | 0 |
| #87 | `1e0a12904838c5a79fd421fd7277640a2384577e` | 6 | 22 |
| #87 | `69c743b3b0b5b887c828650686b19a4d64b82773` | 0 | 1 |
| #87 | `7feb209f77d1a4fb56711e311ef983505a953c1f` | 0 | 3 |
