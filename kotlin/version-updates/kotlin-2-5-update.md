# Kotlin 2.5 Update for Android and KMP

## Overview

Kotlin 2.5.0 was released December 2, 2026. This is a dated release digest, not a replacement for language fundamentals or a recommendation to upgrade every project immediately. The [official release notes](https://kotlinlang.org/docs/whatsnew25.html) distinguish language features that graduated to Stable from new experimental features and the Beta Swift export pipeline.

## Highest-Impact Changes

| Area | Kotlin 2.5 status | Staff engineering decision |
|---|---|---|
| Name-based destructuring | Stable in `only-syntax` mode (default) | Preserve old positional behavior; adopt explicitly named bindings where order is a risk |
| Unused return value checker | Stable, `check` mode by default | Identify ignored immutable transformations and review existing warnings-as-errors policy |
| Version-based overloads, `@IntroducedAt` | Stable | Verify the actual ABI of consumers built with earlier releases |
| Companion extensions and blocks | Experimental | Evaluate type-level APIs without changing public binary contracts |
| Full value classes | Experimental | Model identity-free aggregates but verify representation rather than assuming zero allocations |
| Kotlin/Wasm | Stable with explicit interop exceptions | Validate deployment/runtime and libraries separately |
| Swift export and SwiftPM import | Beta | Test generated Swift-facing APIs and packaging on supported Apple toolchains |

## Stable Language Changes

### Name-based destructuring

With the default `only-syntax` mode the previous declaration syntax still calls positional components; name-based binding is explicitly requested through the new syntax.

```kotlin
data class Coordinates(val latitude: Double, val longitude: Double)

val location = Coordinates(20.0, 45.0)
val (first, second) = location  // positional: 20.0, 45.0
(val longitude, val latitude) = location  // named: 45.0, 20.0
```

The new form protects against accidentally reversing same-typed properties. It is not a silent migration of every positional declaration. See [Data Classes](../language-core/data-classes.md) and the [destructuring documentation](https://kotlinlang.org/docs/destructuring-declarations.html); test renamed properties and compiler options consistently across modules. The optional `name-mismatch` and `complete` modes remain Experimental. `name-mismatch` warns about data-class names that differ from the corresponding property names while keeping positional binding. `complete` changes the parenthesized short form to bind by name.

### Unused return values

The default checker mode reports unused results from marked functions, including much of the standard library. A transformation such as `values.sorted()` does not change the original collection; use its result. Mark owned files/classes with `@MustUseReturnValues` where a returned value is essential. Choose deliberately among the available checker modes, auditing diagnostics instead of blanket suppression. The checker is Stable, but the new Gradle source-set-specific configuration API is Experimental. See the [checker documentation](https://kotlinlang.org/docs/unused-return-value-checker.html).

### Evolving published APIs

`@IntroducedAt` version-based overloads are Stable. Adding a defaulted parameter to a published function does not automatically preserve binary linkage. Verify generated overloads, compatibility snapshots, old compiled consumers and target-specific Swift/Native ABI before promising a compatible upgrade. See [Binary Compatibility and API Evolution](../../android/kotlin-multiplatform/binary-compatibility-api-evolution.md).

## Experimental Language Changes

Companion extensions permit type-level extensions even when the target has no companion object. A companion block declares members accessible through the type rather than a companion object instance; supported targets emit static members. Both features require `-Xcompanion-blocks-and-extensions` (or `-Xcompanion-blocks` for blocks only).

Full value classes extend beyond the stable one-property inline wrapper. They can have multiple properties whose combined value matters, not object identity. For example:

```kotlin
// Experimental: -Xfull-value-classes
value class Dimensions(val width: Int, val height: Int)
```

They generate equality, hash and string functions but not positional components or `copy()`. Use explicit named destructuring where appropriate. This experiment does not guarantee unboxed representation on every JVM/Native use site. Keep published files on stable APIs until the compiler, library, serialization and downstream consumer behavior is verified. See [Value Classes](../language-core/value-classes.md) and [Extensions](../language-core/extensions.md).

## Multiplatform and Toolchain Changes

Kotlin/Wasm is Stable for the browser/WASI targets; JavaScript interop, the WebAssembly Component Model, and the general interoperability annotations `@WasmImport` and `@WasmExport` are excluded from this stabilization. Validate library variants, runtime availability and web accessibility independently.

Swift export is Beta, introduces the `export { swift { ... } }` DSL and supports generating a Swift package in addition to direct Xcode integration. This is not general Swift ABI stability: review iOS 18+ deployment requirements, generic erasure, current class and integration mappings, and consumer builds. SwiftPM import is also Beta. In 2.5.0, `swiftPackageIntegration {}` cannot generate a package from a Kotlin project that imports Swift packages. Support for that combination is planned for 2.5.20. See [Swift Interop](../../android/kotlin-multiplatform/tooling/swift-interop.md).

Kotlin/JVM adds Java 28 target support, which is not equivalent to all Android runtimes supporting Java 28 APIs. KMP library publication also has a new experimental archive format; consuming it is supported, but publishing it is opt-in.

- Direct integration with the Android Gradle plugin (AGP) is deprecated, and the warning appears with any AGP version, including 8.x. Projects using the `kotlin-android` plugin should move to AGP 9.0 or later and its built-in Kotlin support. KMP projects using `androidTarget` with `com.android.application` or `com.android.library` should also move to AGP 9.0 or later; library modules migrate to Google's Android-KMP library plugin and rename `androidTarget` to `android`. The minimum supported AGP version is 8.8.2. See the [Android and Gradle changes](https://kotlinlang.org/docs/whatsnew25.html).
- The compiler requires JDK 17 or later to run. Choose a compatible Gradle daemon JDK explicitly because `jvmToolchain()` does not set the daemon's JDK.
- The compiler rejects `-language-version` 2.0 and 2.1 and warns on 2.2.
- Kotlin/Native drops support for Intel macOS build hosts. The `macosX64`, `tvosX64`, `watchosX64` and `watchosArm32` targets now cause errors. Kotlin/Native Android NDK targets are deprecated.

## Upgrade Checklist

- Verify the daemon JDK on developer machines and CI. Audit explicit language-version settings and Native target declarations before bumping Kotlin.
- Check for the AGP integration deprecation warning. Plan the move to AGP 9.0 or later as its own migration, especially where warnings fail the build or KMP modules declare `androidTarget`.
- Inventory compiler plugins and their Kotlin compatibility, including Compose, DI, symbol processing and serialization. Keep Kotlin, AGP, JDK, KSP, compiler plugins, Xcode and deployment targets on a tested matrix.
- Compile each configured target; run JVM and device regression tests and review Kotlin diagnostics, public ABI and generated API changes.
- Keep Experimental features behind controlled experiment boundaries. Treat Beta export as an explicit consumer/distribution decision.
- Measure incremental build, application runtime and artifact size impacts independently.
- For personal projects, perform available checks locally or within free CI allowances; do not assume that all hosted Apple tests fit a budget.

## Probing Questions

1. Why does Kotlin 2.5 not automatically repair an existing swapped-coordinate destructuring bug?
2. What new risks can the default unused-return-value checker reveal during an upgrade?
3. Does stable version overloading conclusively guarantee compatibility with an existing Swift binary?
4. How would you evaluate a full value class or Kotlin/Wasm for use in production?

## Answer Key

1. The old `val (x, y)` form still binds component positions in the default mode; use the explicit new syntax for name-based access and verify old uses separately.
2. Ignored transformation or other marked return values become diagnostics. Audit useful warnings and deliberately ignorable effects; warnings-as-errors can surface adoption work.
3. No. Confirm the exact generated signatures, linkage of old clients and Native/Swift export ABI on the selected toolchain; Swift export remains Beta.
4. A full value class is Experimental, so keep it out of unvalidated public contracts and measure actual representation. Kotlin/Wasm is Stable, but runtime, libraries and excluded interop features require their own readiness checks.

## Further Reading

- [What's new in Kotlin 2.5.0](https://kotlinlang.org/docs/whatsnew25.html) — dated release, feature maturity, compiler changes.
- [Kotlin 2.5 compatibility guide](https://kotlinlang.org/docs/compatibility-guide-25.html).
- [Kotlin stability levels](https://kotlinlang.org/docs/components-stability.html) — interpret the release status of each feature.
- [Unused return value checker](https://kotlinlang.org/docs/unused-return-value-checker.html).
- [Destructuring declarations](https://kotlinlang.org/docs/destructuring-declarations.html).
- [Swift export](https://kotlinlang.org/docs/native-swift-export.html).
- [Kotlin 2.4 release digest](kotlin-2-4-update.md) — historical comparison.
