# Android Platform Compatibility Program

## Overview

Android compatibility is an annual engineering program, not a late change to `targetSdk`. Four values have different jobs: `minSdk` defines the oldest runtime the app supports; `compileSdk` exposes APIs to the compiler; `targetSdk` opts the app into compatibility behaviors and is constrained by distribution policy; the device API level decides runtime availability. Updating one does not substitute for testing the others.

Google Play states that since August 31, 2026, new phone/tablet apps and updates must target Android 16 (API 36) or higher, with different floors for Wear OS, Automotive OS, TV, and XR. Existing-app availability has a separate target requirement, and the published extension ended November 1, 2026. These dates are deliberately recorded in the currency watchlist because the official Play page, not this paragraph, is authoritative when planning a release.

## Annual Workflow

1. Inventory platform-touching capabilities: permissions, background work, foreground services, storage, notifications, media, WebView, edge-to-edge, native code, package visibility, and third-party SDKs.
2. Upgrade the toolchain using the official AGP/Gradle/JDK/API compatibility matrix. Keep this distinct from raising `targetSdk` so toolchain failures and behavior changes are diagnosable.
3. Compile against the new SDK and remove blocked/private API assumptions.
4. Test behavior changes that affect all apps on the new OS before opting in.
5. Raise `targetSdk`, then test target-gated changes and Play policy flows.
6. Run a device/API matrix including the oldest supported release, current production concentration, the new OS, low-memory hardware, and relevant form factors.
7. Stage rollout with kill switches, crash/ANR gates, permission and funnel telemetry, and a server-compatible rollback plan.

Use Android compatibility toggles during development to isolate target-gated changes, but do not mistake toggles for release validation. Exercise clean install, upgrade from multiple production versions, restore/backup, permission denial and auto-reset, process death, background/foreground transitions, notification delivery, deep links, and OEM-specific critical paths.

## 2027 Release Calendar

As of December 30, 2026, these are announced upcoming milestones, not requirements already in force or a single universal Play policy. Keep the policy owners and dates in the release calendar, with an internal buffer; recheck the linked official pages before submission. Form-factor exemptions and enrollment rules can differ.

| Announced date | Scope and action | Official source |
|---|---|---|
| January 2027 | Global Android developer verification rollout begins through seven participating stores, expanding gradually to other installation sources; other stores planned by March. See [verification inventory](android-developer-verification.md). | [Distributor timeline](https://developer.android.com/developer-verification/guides/distributor-resources) |
| January 27 | Apps targeting API 37+ must use the location button for one-time/infrequent location requests; justify precise location permission if picker/coarse is insufficient. Broad contacts access restricted to core functionality; otherwise use Contact Picker. | [Sensitive permissions policy preview](https://support.google.com/googleplay/android-developer/answer/16909972) |
| February 1 | Play blocks updates that lack [16 KB page-size support](16kb-page-sizes.md) for apps targeting API 35+ on 64-bit devices. | [Play compatibility requirement](https://developer.android.com/guide/practices/page-sizes#google-play-compatibility-requirement) |
| February 15 | Apps and games must meet documented daily P90 anonymous RSS + swap and bitmap thresholds on phones/tablets, evaluated over a rolling 7-day period; exceeding them may affect visibility and publishing. Monitor Android vitals and remediate memory regressions. | [Memory optimization policy preview](https://support.google.com/googleplay/android-developer/answer/18852573) |
| February 15 | [DEX code optimization](../android/performance/app-size-and-r8.md#play-dex-code-optimization) applies across form factors. Apps above 10 MB of DEX and games above 50 MB must reach 25% in each metric that Play can evaluate. | [DEX optimization policy preview](https://support.google.com/googleplay/android-developer/answer/18852573) |
| April | Standard apps must meet Tier 3 adaptive quality for foldables; new apps and updates need three foldable screenshots in addition to two phone screenshots. Games have their own screenshot requirement (three foldable plus one phone), and Tier 3 enforcement starts in August. | [Adaptive app requirements](https://developer.android.com/blog/posts/google-play-adaptive-quality-standards?hl=en), [game requirements](https://developer.android.com/blog/posts/elevating-game-quality-foldables-large-screens-google-play?hl=en) |
| August | New and updated ordinary phone/tablet apps must target API 37 (Android 17); budget for the large-screen opt-out removal. Confirm form-factor rules and exact cutoff on the live requirements. | [Adaptive app timeline](https://developer.android.com/blog/posts/google-play-adaptive-quality-standards?hl=en), [target API requirements](https://developer.android.com/google/play/requirements/target-sdk) |
| August 25 | Target API 37+ apps requesting local network permission must submit a Play Console declaration; use device pickers when sufficient, reserve permission for core functionality. | [Sensitive permissions policy preview](https://support.google.com/googleplay/android-developer/answer/16909972) |
| August 31 | PBL 9+ required for publishing new apps and updates that use the Play Billing Library; approved extensions run to November 1. Already published binaries are not disabled by this deadline. | [Billing deprecation FAQ](https://developer.android.com/google/play/billing/deprecation-faq), [billing architecture](../mobile-system-design/play-billing-and-subscriptions.md) |
| September 30 | Firebase Test Lab shuts down. Plan the [device-test pipeline migration](ci-cd-for-mobile.md#7-ui-tests-on-firebase-test-lab) before then. | [Test Lab migration](https://firebase.google.com/docs/test-lab/migrate) |

## Android 16 / 17 Target-Upgrade Checklist

OS-version requirements and target gates are separate. Test both OS upgrade with the existing app and the new target build on the new OS.

- All apps on Android 17: [device-RAM-based memory limits](../android/performance/memory-management-and-leaks.md) and [the extension of existing SMS OTP protections to WebOTP](../android/os-internals/broadcast-receivers.md). Test memory pressure and use supported SMS verification APIs.
- Target API 36+ on Android 16+: [predictive back behavior](../android/architecture/navigation.md), default system animations and migration from legacy back interception; large-screen orientation, aspect ratio and resizability constraints generally ignored with documented exemptions and a temporary API 36 opt-out.
- Target API 37+ on Android 17+: new [lock-free MessageQueue](../android/concurrency/threads-and-looper.md); [immutable static final fields](../android/os-internals/package-manager-installation-classloading.md); LAN access through runtime permission or system picker; standard SMS OTP delay; large-screen opt-out removed. Audit reflective dependencies and exercise denied permissions and resize/recreation.
- Target API 37+ on Android 17+: platform CT and ECH are enabled by default. CT depends on configuration and trust anchors, and ECH needs networking-library and server support. See [network security configuration guidance](../security/certificate-pinning.md).

Use the [Android 16 target changes](https://developer.android.com/about/versions/16/behavior-changes-16), [Android 17 all-app changes](https://developer.android.com/about/versions/17/behavior-changes-all), and [Android 17 target changes](https://developer.android.com/about/versions/17/behavior-changes-17) as the authoritative matrix; this is a selected risk list, not the full platform changelog.

## Ownership

A Staff-level program has a named DRI, capability owners, a dependency/SDK escalation list, policy and store-console owners, and deadlines earlier than the Play cutoff. The release train needs buffer for SDK vendors, app review, staged rollout, and hotfixes. Dashboards segment failures by OS, target, app version, device model, install/upgrade path, and capability.

Do not freeze `minSdk` and `targetSdk` into the same decision. Raising `minSdk` removes users and can simplify code; raising `targetSdk` changes behavior and preserves old-device support. Decide each with separate evidence.

## Failure Modes

- The build compiles with a new SDK but runtime behavior was never tested.
- A third-party SDK declares incompatible components, permissions, or native binaries.
- Teams discover target-gated foreground-service or permission changes during final rollout.
- Only clean installs are tested, missing upgrade and restored-state failures.
- Phone policy is copied to Wear, TV, Automotive, or XR despite different requirements.

## Android 18 preview watchlist (Beta 1, December 2026)

[Android 18 Beta 1](https://developer.android.com/blog/posts/the-first-beta-of-android-18) is a preview, not a final API 38 release or a Play target deadline. The [published behavior changes](https://developer.android.com/about/versions/18/features-and-changes) identify migration candidates; enforcement and thresholds may change during beta.

| Area | Scope / preview expectation | Verification task |
|---|---|---|
| Elevated background-process memory | All apps on Android 18; staged activation during beta. RAM-tiered soft limits on specific elevated roles with no visible UI trigger reclaim/throttling rather than an immediate kill. | Measure active working sets while UI is hidden; trim cold caches and keep background workers lean. |
| Lock-free `MessageQueue` | From Beta 1, applies to all apps regardless of target SDK. Reflective reads of legacy private fields such as `mMessages` return `null`. | Test older-target builds and SDKs. Move monitoring to supported Looper or profiling APIs and update UI test dependencies. |
| ART sealed-class verification | Beta 1 checks Java sealed class and interface restrictions at class load time. Invalid hierarchies can raise `VerifyError`. | Exercise dynamic DEX loading, custom class loaders and instrumentation that changes sealed hierarchies. |
| Legacy Camera1 | Expected shutdown for target SDK 38+, including third-party SDKs that still call the deprecated API. | Inventory `android.hardware.Camera`; move affected use cases to CameraX or Camera2. |
| Implicit URI grants | Target 38+ sharing/capture intents must explicitly grant appropriate URI access. Announced but not yet enforced in Beta 1. | Test least-privilege read/write flags using StrictMode and the evolving compatibility test controls. |
| WebView content access | Target 38+ defaults `allowContentAccess` to false. | Audit local content loading, preserve deny-by-default behavior; explicitly allow only narrowly controlled trusted content when necessary. |

Keep production targeting decisions separate from preview readiness. Re-check the final SDK, behavior-change documentation and Play deadlines independently before enforcing these as release gates.

## Probing Questions

1. Explain `minSdk`, `compileSdk`, `targetSdk`, and runtime API level.
2. Why split the toolchain upgrade from the target-SDK change?
3. Which test cohorts belong in the annual program?
4. Why is a Play deadline a release-engineering concern months earlier?
5. What evidence supports raising `minSdk`?

## Answer Key

1. They control install eligibility, compile-time API visibility, opted-in behavior/policy, and actual device capability respectively.
2. Separating changes narrows failures and lets teams validate build-system migration before behavior changes.
3. Clean and upgraded installs across oldest/current/new OS versions, key OEMs/form factors, permission states, process/background transitions, restored data, and native-code devices.
4. Vendor fixes, testing, review, staged rollout, and remediation require buffer before submission is blocked.
5. Active-user/device distribution, maintenance and security cost, feature needs, revenue/support impact, and an explicit sunset plan—not convenience alone.

## Further Reading

- [Google Play target API requirements](https://developer.android.com/google/play/requirements/target-sdk)
- [Android behavior changes](https://developer.android.com/about/versions/16/behavior-changes-all)
- [Android Gradle plugin releases and compatibility](https://developer.android.com/build/releases/gradle-plugin)
- [16 KB page-size support](https://developer.android.com/guide/practices/page-sizes)
