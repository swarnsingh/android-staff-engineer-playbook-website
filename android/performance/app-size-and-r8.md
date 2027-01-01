# App Size and R8 (ProGuard)

## Overview

A Staff Engineer understands that Application Size is directly correlated to User Acquisition Cost (UAC). Google's internal data shows that for every 6MB increase in APK size, install conversion rates drop by 1%. If your marketing team spends $100,000 driving users to your Play Store page, a bloated 150MB APK will literally cost the company thousands of dollars in lost installs.

To fight bloat, Android relies on **R8** (the modern replacement for ProGuard). R8 is a compiler that performs three critical steps during the release build: **Shrinking, Obfuscation, and Optimization**.

## Why It Matters

When you add the `Retrofit` or `Guava` library to your `build.gradle` file, you are adding thousands of classes and methods to your app. If you only use one specific `Retrofit` annotation, the other 999 classes are dead weight.

If you ship an APK without R8, you are shipping all of that dead weight to the user. Furthermore, your codebase is easily decompiled by attackers who can read your exact class and variable names. R8 strips the dead weight and renames the surviving classes to meaningless letters (`a.b.c`), saving space and adding a layer of security through obscurity.

## Historical Context

- **ProGuard:** The original Java bytecode shrinker. It was notoriously difficult to configure. If you misconfigured your `proguard-rules.pro` file, the app would compile perfectly but instantly crash on startup with a `ClassNotFoundException`.
- **D8 / R8 (2019+):** Google completely rewrote the shrinker to be deeply integrated into the Android Gradle Plugin. R8 converts Java Bytecode (`.class`) directly into Android Dalvik Bytecode (`.dex`), whereas ProGuard required an intermediate step. R8 is significantly faster and produces smaller APKs. R8 uses the exact same `proguard-rules.pro` syntax for backwards compatibility.

## First Principles

R8 performs three distinct operations:

1.  **Shrinking (Tree Shaking):** R8 starts at your Android Manifest (Activities, Services, etc.) and traces every single method call. If a method or class is never reached during this trace, R8 completely deletes it from the final APK.
2.  **Obfuscation:** For all the surviving classes and methods, R8 renames them. `UserRepository.kt` becomes `a.kt`. `fetchUsers()` becomes `b()`. This drastically reduces the size of the DEX string pool.
3.  **Optimization:** R8 rewrites your actual code. If you have an `if (false)` block, R8 deletes it. If you have a getter method `getName()` that just returns a variable, R8 might delete the method and inline the direct variable access everywhere it is used.

## Mental Model

Think of your codebase as a **Massive Jigsaw Puzzle Kit**.
- You bought a 5,000 piece kit, but your specific picture only requires 500 pieces.
- **Shrinking:** R8 throws the remaining 4,500 pieces in the trash.
- **Obfuscation:** R8 sands off the original manufacturer logos from the back of the 500 pieces so competitors can't easily figure out where you bought them.
- **Optimization:** R8 notices that two puzzle pieces are always locked together, so it superglues them into a single, faster-to-handle piece (Inlining).

## Internal Mechanics

### The `@Keep` Annotation and `proguard-rules.pro`

R8's static analysis is powerful, but it is blind to **Reflection**. 
If you use `Gson` to parse JSON from the network, `Gson` uses reflection to look up the names of your data class variables at runtime.

```kotlin
// JSON: { "first_name": "John" }
data class User(val first_name: String)
```
If R8 obfuscates this, `User` becomes `a`, and `first_name` becomes `b`. When the JSON arrives, Gson looks for `first_name`, can't find it, and returns `null`.

**The Fix:** You must explicitly tell R8 to leave this class alone.
```kotlin
@Keep // Tells R8: "Do not shrink or obfuscate anything in this class!"
data class User(val first_name: String)
```

Alternatively, you write rules in your `proguard-rules.pro` file:
```proguard
# Keep all classes in the models package
-keep class com.example.app.models.** { *; }
```

### Resource Shrinking

Resource shrinking removes resources identified as unused. Dynamic name lookup needs explicit analysis and possibly tools:keep; default string-name heuristics differ from strict mode. Do not rely on an older 1x1 replacement implementation as the current contract.

### AGP 9 optimizer changes

The [AGP 9 release notes](https://developer.android.com/build/releases/agp-9-0-0-release-notes) specify that resource shrinking is integrated into R8 and always uses precise shrinking; obsolete `android.r8.integratedResourceShrinking` and `android.enableNewResourceShrinker.preciseShrinking` Gradle properties now cause errors. R8 also accepts `-processkotlinnullchecks keep|remove_message|remove` (choose **one** argument). The default `remove_message` retains null checks but removes the compiler-generated messages; `keep` preserves those checks, while `remove` eliminates them and can change failure behavior at Java/Kotlin boundaries. Baseline release performance, size, retraced stack traces and reflection/serialization/integration behavior rather than choosing the strongest rule indiscriminately.

## Architecture

```mermaid
graph TD
    subgraph "Gradle Build"
        Code[Kotlin/Java Code] --> Javac[KotlinC / Javac]
        Javac --> Classes[.class files]
        Libs[3rd Party AARs] --> Classes
        
        Classes --> R8[R8 Compiler]
        Rules[proguard-rules.pro] --> R8
    end
    
    subgraph "R8 Output"
        R8 -->|Shrinks/Obfuscates/Optimizes| DEX[.dex files]
        R8 -->|Generates mapping| Map[mapping.txt]
    end
```

## Production Example

**The `mapping.txt` File and Crashlytics**

Because R8 renames all your classes to `a.b.c`, if your app crashes in production, your Crashlytics dashboard will show a completely useless stack trace:
```text
NullPointerException: 
  at a.b.c(Unknown Source)
  at d.e.f(Unknown Source)
```

To solve this, R8 generates a `mapping.txt` file during the build. This file acts as a dictionary (e.g., `com.example.UserRepository -> a`). 
For App Bundles built with AGP 4.1 or later, Play obtains the obfuscation mapping from the bundle automatically. For APK releases, upload the matching mapping manually to Play Console. Firebase Crashlytics has its own mapping upload through the Crashlytics Gradle plugin (unless disabled); verify it succeeded for the exact release variant. Archive matching mappings so you can retrace reports after release.

### Play DEX code optimization

From February 15, 2027, the announced Play policy applies across form factors to apps with more than 10 MB of DEX code and games with more than 50 MB. Play requires at least 25% coverage for each available metric: obfuscation, optimization and shrinking. Some builds lack optimization or shrinking metrics, so Play evaluates the figures it can report. Check the uploaded bundle in Play Console's App Bundle Explorer and validate the optimized release build. [Play policy preview](https://support.google.com/googleplay/android-developer/answer/18852573) · [Release calendar](../../release-engineering/android-platform-compatibility.md#2027-release-calendar)

## Tradeoffs

**Aggressive Optimization vs Build Times**

- **Full mode:** Default since AGP 8.0; it was opt-in starting in AGP 7.0. Inspect the actual AGP configuration rather than treating fullMode=true as a new maximum setting.
- **The Catch:** Full mode will break poorly written 3rd party SDKs that rely on reflection without providing their own Consumer ProGuard rules. It also drastically increases the release build time on your CI server.
- **Decision:** Validate optimized release paths and narrowly scoped consumer rules. Integration time, artifact reduction and runtime gain depend on the project; no fixed three-day/10%/5% result is established here.

## Failure Modes

- **Testing only on Debug:**
  `minifyEnabled` is strictly disabled on `Debug` builds because R8 takes minutes to run. If a developer uses reflection (like `Gson`) but forgets the `@Keep` annotation, the app works perfectly on their emulator. The moment it builds for Release, R8 destroys the class, and the app crashes on the first network call.
  *(Fix: Require all QA testing to be done on a `Release` variant, or a `Staging` variant with `minifyEnabled true`).*
- **The `shrinkResources` Dynamic Trap:**
  getIdentifier is a dynamic resource lookup, not Java reflection. For example:
  `resources.getIdentifier("icon_$name", "drawable", packageName)`
  Default shrinking can retain names inferred from string constants; strict mode changes that behavior. Test the dynamic naming contract and add narrow tools:keep rules where necessary rather than assuming every dynamic lookup is deleted.
  *(Fix: You must create a `res/raw/keep.xml` file and explicitly use `tools:keep="@drawable/icon_*"` to protect dynamic resources).*

## Staff Engineer Thinking

When reviewing App Size, a Staff engineer looks holistically at the App Bundle:

1.  **Android App Bundles (AAB):** We never ship `.apk` files to the Play Store anymore. We ship `.aab`. An AAB contains all resources for all device densities (xxhdpi, hdpi) and languages. Google Play looks at the specific user's phone (e.g., a Spanish user with an xxhdpi screen) and generates a custom, tiny APK just for them. I verify that we are heavily utilizing AABs and not bypassing them.
2. **Asset choice:** Vectors suit appropriately sized, simple icons; Android recommends limiting them to about 200x200dp because large/complex paths may be expensive. Compare rendering and size before replacing raster illustrations.
3.  **ProGuard Rule Scoping:** I ensure that library modules (like a custom UI library built by another team) ship their own `-consumer-proguard-rules.pro` files inside their `.aar`. The main app module should not be responsible for writing keep rules for a library's internal reflection needs.

### App size governance

App size is a platform budget, not a cleanup chore after marketing complains. Give each major owner a budget and make CI report attribution.

| Budget | Owner | Gate |
|---|---|---|
| Base install size | App platform | Fail release candidate if any target device exceeds budget |
| DEX growth | Feature/module owner | Warn on > 100 KB, require approval on > 500 KB |
| Native library growth | SDK/platform owner | Require ABI justification and per-ABI size report |
| Resources/assets | Design system or feature owner | Require optimized format and density review |
| Dynamic feature size | Feature owner | Require install-time/on-demand decision record |

The useful report is not "the app grew by 2 MB." It is "checkout added 1.2 MB DEX through payment-sdk, design-system added 600 KB drawables, maps added 4 MB arm64 native code." Staff engineers need owner attribution so size work does not become a vague platform tax.

Run size checks on release-like, minified AABs. Debug APK size is noise.

## Common Misconceptions

- **"R8 prevents reverse engineering."** False. R8 obfuscation renames variables, making it *annoying* to read decompiled code. It does not encrypt the code. A determined attacker can easily follow the flow of `a.b.c()`. True security requires the [Android Keystore](../networking-and-security/security-and-keystore.md).
- **"I don't need R8 because modern phones have 256GB of storage."** The size on disk isn't the primary issue. The primary issue is the download size over a cellular network (UAC), and the RAM required to load a massive DEX file into memory upon initialization.

## Probing Questions

1.  What are the three distinct steps R8 performs to reduce the size of your Android application?
2.  Explain why a developer must use the `@Keep` annotation on Kotlin Data Classes that are parsed from JSON using libraries like Gson.
3.  If an application crashes in production with a stack trace consisting of `a.b.c(Unknown Source)`, what release-specific file and upload configuration should you check in Crashlytics?
4.  Describe how R8 "Shrinking" (Tree Shaking) differs from R8 "Optimization".
5.  What is the `shrinkResources` flag, and how can dynamically loading drawables by their String name cause it to break your app?
6.  Explain the architectural difference between shipping a legacy `.apk` and a modern Android App Bundle (`.aab`) to the Google Play Store.
7.  Why is it extremely dangerous to rely solely on `Debug` builds when verifying the functionality of a new feature?
8.  How does replacing multiple `.png` files for different screen densities with a single XML `VectorDrawable` impact the final application size?
9.  If you enable `android.enableR8.fullMode=true`, what specific types of 3rd party libraries are most likely to crash on startup?
10. Describe the business impact (User Acquisition Cost) of failing to implement R8 in a consumer-facing application.

## Answer Key

1. **What are the three distinct steps R8 performs to reduce the size of your Android application?**
   Shrinking (Tree Shaking to remove unused code), Obfuscation (renaming surviving classes and methods to short, meaningless names), and Optimization (rewriting code for efficiency, like inlining methods).
2. **Explain why a developer must use the `@Keep` annotation on Kotlin Data Classes that are parsed from JSON using libraries like Gson.**
   Gson uses reflection at runtime to match JSON keys to class field names. If R8 obfuscates the class fields, Gson won't find the correct names and will fail. `@Keep` tells R8 not to obfuscate or shrink that class.
3. **If an application crashes in production with a stack trace consisting of `a.b.c(Unknown Source)`, what release-specific file and upload configuration should you check in Crashlytics?**
   Check the exact release variant’s `mapping.txt`, which maps obfuscated R8 names back to the original symbols, and verify the Crashlytics Gradle plugin’s mapping upload succeeded.
4. **Describe how R8 "Shrinking" (Tree Shaking) differs from R8 "Optimization".**
   Shrinking statically analyzes the execution path and deletes completely unused classes and methods. Optimization actively alters the surviving code (e.g., removing dead `if` branches, inlining functions) to make it execute faster.
5. **What is the `shrinkResources` flag, and how can dynamically loading drawables by their String name cause it to break your app?**
   getIdentifier is resource lookup. Default shrinker name heuristics and strict mode differ; preserve required dynamic resources through tested, scoped keep declarations rather than assuming all dynamic names are removed.
6. **Explain the architectural difference between shipping a legacy `.apk` and a modern Android App Bundle (`.aab`) to the Google Play Store.**
   An `.apk` contains all resources for all possible devices. An `.aab` is a publishing format containing everything, allowing Google Play to dynamically generate a custom, stripped-down `.apk` containing only the specific densities and languages the downloading user needs.
7. **Why is it extremely dangerous to rely solely on `Debug` builds when verifying the functionality of a new feature?**
   Debug builds run with `minifyEnabled false`. Code that breaks under R8 (e.g., missing ProGuard rules for reflection) will work perfectly in Debug but crash instantly in a Release build.
8. **How does replacing multiple `.png` files for different screen densities with a single XML `VectorDrawable` impact the final application size?**
   A compact vector can replace density-specific raster icons, but complex/large illustrations may render more slowly or be larger than a compressed raster. Measure both artifact size and drawing cost for the intended dimensions.
9. **If you enable `android.enableR8.fullMode=true`, what specific types of 3rd party libraries are most likely to crash on startup?**
   Libraries that rely heavily on Reflection but fail to bundle their own `-consumer-proguard-rules.pro` file, as `fullMode` performs extremely aggressive inlining and class merging.
10. **Describe the business impact (User Acquisition Cost) of failing to implement R8 in a consumer-facing application.**
    Failing to use R8 causes a massive, bloated APK size. Increased download size directly correlates with significantly lower install conversion rates on cellular networks, costing the company thousands of dollars in wasted marketing/user-acquisition spend.

## Further Reading

- [`jank.md`](jank.md) — How smaller, optimized code paths from R8 prevent UI stuttering.
- [`baseline-profiles.md`](baseline-profiles.md) — The AOT compilation step that occurs *after* R8 generates the final DEX file.
- [Android Developers: Enable app optimization with R8](https://developer.android.com/topic/performance/app-optimization/enable-app-optimization)

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/studio/write/vector-asset-studio)
- [Primary documentation or owning implementation](https://developer.android.com/topic/performance/app-optimization/customize-which-resources-to-keep)
- [Primary documentation or owning implementation](https://developer.android.com/topic/performance/app-optimization/enable-app-optimization)
- [Play Console deobfuscation mapping and native symbols](https://support.google.com/googleplay/android-developer/answer/9848633)
- [Crashlytics deobfuscation](https://firebase.google.com/docs/crashlytics/android/get-deobfuscated-reports)
