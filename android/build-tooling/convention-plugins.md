# Convention Plugins — Gradle's Build Logic as Code

> A 200-module Android project that pastes the same 50 lines of Gradle into every `build.gradle.kts` is a maintenance disaster. Convention plugins let you write that config once, in proper Kotlin, with tests, version-catalog refs, and a single upgrade path. Staff-level mastery is knowing how to set up `build-logic/`, write `Plugin<Project>` subclasses, organize plugins by responsibility, and use them to enforce build-time invariants across every module in your codebase.

---

## Why Convention Plugins

The problem they solve: a feature module's `build.gradle.kts` typically does ~30 things — Android library plugin, Kotlin, compose compiler, Hilt KSP, Room KSP, KotlinX serialization, default `compileSdk`, `minSdk`, Java 17 toolchain, lint rules, test config, ProGuard, ABI splits. Copy that into 50 feature modules and you've got 1,500 lines of duplicated config.

Worse: upgrading `compileSdk` from 34 to 35 means editing 50 files. Adding a lint rule means 50 PR threads.

**Convention plugins** centralize the config. Every module becomes a one-liner:

```kotlin
// :feature:cart:impl/build.gradle.kts
plugins {
    id("yourorg.android.feature")
}
```

The plugin applies Android, Kotlin, Compose, Hilt, lint, tests — everything. Upgrading `compileSdk`: one edit in `build-logic/`. All 50 modules upgrade simultaneously, atomically.

This is build-logic as **first-class code**, not config-file copy-paste.

---

## The Composite Build Structure

```mermaid
flowchart LR
    Catalog["Version catalog"] --> Plugins["build-logic composite build<br/>small convention plugins"]
    Plugins --> App["Application modules"]
    Plugins --> Library["Android / JVM library modules"]
    Plugins --> Feature["Feature modules"]
    Base["Base conventions"] --> Compose["Compose convention"]
    Base --> Hilt["Hilt convention"]
    Compose --> Feature
    Hilt --> Feature
```

Convention plugins encode small composable capabilities; modules opt into the minimum set they need instead of inheriting one opaque plugin that couples every build feature.

**`build-logic/`** is a separate Gradle composite build. It compiles BEFORE the main project (Gradle resolves convention plugins, then uses them).

`build-logic/settings.gradle.kts`:

```kotlin
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
    versionCatalogs {
        create("libs") {
            from(files("../gradle/libs.versions.toml"))
        }
    }
}

rootProject.name = "build-logic"
include(":convention")
```

Root `settings.gradle.kts` includes the composite build:

```kotlin
pluginManagement {
    includeBuild("build-logic")          // ← key line
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

rootProject.name = "yourapp"
include(":app")
include(":feature:cart:api", ":feature:cart:impl")
// ...
```

---

## A Plugin from Scratch

Tasks:
1. Implement `Plugin<Project>`.
2. Register it with a Gradle plugin ID.
3. Apply by ID in consumer module.

`build-logic/convention/build.gradle.kts`:

```kotlin
plugins {
    `kotlin-dsl`
}

dependencies {
    compileOnly(libs.android.gradlePlugin)
    compileOnly(libs.kotlin.gradlePlugin)
    compileOnly(libs.ksp.gradlePlugin)
    compileOnly(libs.compose.gradlePlugin)
}

gradlePlugin {
    plugins {
        register("androidLibrary") {
            id = "yourorg.android.library"
            implementationClass = "AndroidLibraryConventionPlugin"
        }
        register("androidApplication") {
            id = "yourorg.android.application"
            implementationClass = "AndroidApplicationConventionPlugin"
        }
        register("androidFeature") {
            id = "yourorg.android.feature"
            implementationClass = "AndroidFeatureConventionPlugin"
        }
        register("androidCompose") {
            id = "yourorg.android.compose"
            implementationClass = "AndroidComposeConventionPlugin"
        }
        register("androidHilt") {
            id = "yourorg.android.hilt"
            implementationClass = "AndroidHiltConventionPlugin"
        }
    }
}
```

The `kotlin-dsl` plugin gives you direct access to Gradle's Kotlin DSL inside the plugin (so you can write `tasks.withType<KotlinCompile> { ... }` etc.).

---

## Example: Android Library Convention

`AndroidLibraryConventionPlugin.kt`:

```kotlin
import com.android.build.api.dsl.LibraryExtension
import org.gradle.api.Plugin
import org.gradle.api.Project
import org.gradle.kotlin.dsl.configure
import org.gradle.kotlin.dsl.withType
import org.jetbrains.kotlin.gradle.tasks.KotlinCompile

class AndroidLibraryConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        with(pluginManager) {
            apply("com.android.library")
            // AGP 9+ supplies built-in Kotlin for Android modules.
        }

        extensions.configure<LibraryExtension> {
            compileSdk = 37
            defaultConfig {
                minSdk = 26
                testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
                consumerProguardFiles("consumer-rules.pro")
            }
            buildFeatures {
                buildConfig = false   // disabled by default; modules can enable
            }
            compileOptions {
                sourceCompatibility = JavaVersion.VERSION_17
                targetCompatibility = JavaVersion.VERSION_17
            }
            buildTypes {
                release {
                    isMinifyEnabled = false   // libraries don't minify
                }
            }
            packaging {
                resources {
                    excludes += "/META-INF/{AL2.0,LGPL2.1}"
                }
            }
        }

        tasks.withType<KotlinCompile>().configureEach {
            compilerOptions {
                jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
                freeCompilerArgs.addAll(
                    "-opt-in=kotlin.RequiresOptIn",
                )
            }
        }

        dependencies {
            "testImplementation"(versionCatalogLibrary("junit"))
            "androidTestImplementation"(versionCatalogLibrary("androidx.test.ext.junit"))
        }
    }
}

// Helper to grab a versionCatalog reference at apply time
private fun Project.versionCatalogLibrary(alias: String) =
    extensions.getByType(org.gradle.api.artifacts.VersionCatalogsExtension::class.java)
        .named("libs")
        .findLibrary(alias).orElseThrow().get()
```

Now any module that wants library defaults:

```kotlin
// :core:network/build.gradle.kts
plugins {
    id("yourorg.android.library")
}

android.namespace = "com.example.network"

dependencies {
    api(libs.retrofit.core)
    implementation(libs.okhttp.logging)
}
```

Two lines and a namespace. Done.

---

## Governance Rules

Convention plugins are platform APIs. Treat them with the same care as a shared SDK.

| Rule | Why |
|---|---|
| One plugin per module type | Prevents feature teams from composing ad-hoc Gradle behavior |
| Plugin changes require build-platform review | A bad convention breaks the whole repo |
| Every convention plugin has functional tests | Gradle behavior changes across versions |
| Breaking behavior gets a migration window | Hundreds of modules may consume the plugin |
| Defaults are strict; escape hatches are explicit | Paved road stays safe without blocking rare needs |

Good escape hatches are named and searchable:

```kotlin
androidPlatform {
    enableBuildConfig = true       // explicit exception
    allowRawMaterialImports = false
}
```

Avoid "just override it in your module" culture. If many modules need the escape hatch, the convention is wrong and should be redesigned.

---

## Composing Plugins — The Feature Plugin

`AndroidFeatureConventionPlugin.kt` builds on the library plugin:

```kotlin
class AndroidFeatureConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        with(pluginManager) {
            apply("yourorg.android.library")
            apply("yourorg.android.hilt")
            apply("yourorg.android.compose")
        }

        extensions.configure<LibraryExtension> {
            defaultConfig {
                testInstrumentationRunnerArguments["clearPackageData"] = "true"
            }
            testOptions {
                animationsDisabled = true
            }
        }

        dependencies {
            "implementation"(libs.findLibrary("androidx.hilt.navigation.compose").get())
            "implementation"(libs.findLibrary("androidx.lifecycle.viewmodel.compose").get())
            "implementation"(libs.findLibrary("androidx.navigation.compose").get())

            "implementation"(libs.findLibrary("kotlinx.coroutines.android").get())

            "testImplementation"(libs.findLibrary("kotlinx.coroutines.test").get())
            "testImplementation"(libs.findLibrary("turbine").get())
        }
    }
}
```

A feature module declares:

```kotlin
plugins {
    id("yourorg.android.feature")
}
```

Inherits: Android library + Hilt + Compose + all feature-specific deps. ~30 lines of Gradle reduced to one.

---

## Compose Convention Plugin

`AndroidComposeConventionPlugin.kt`:

```kotlin
class AndroidComposeConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        with(pluginManager) {
            apply("org.jetbrains.kotlin.plugin.compose")
        }

        val extension = extensions.getByType<LibraryExtension>()
        extension.apply {
            buildFeatures {
                compose = true
            }
        }

        extensions.configure<ComposeCompilerGradlePluginExtension> {
            stabilityConfigurationFiles.add(
                rootProject.layout.projectDirectory.file("compose-stability.txt")
            )
            // Strong skipping is enabled by default since Kotlin 2.0.20.
            
            // Enable Compose Compiler metrics in CI builds:
            if (System.getenv("ENABLE_COMPOSE_METRICS") == "true") {
                metricsDestination.set(
                    rootProject.layout.buildDirectory.dir("compose-metrics/${project.name}")
                )
                reportsDestination.set(
                    rootProject.layout.buildDirectory.dir("compose-metrics/${project.name}")
                )
            }
        }

        dependencies {
            val bom = libs.findLibrary("androidx.compose.bom").get()
            "implementation"(platform(bom))
            "androidTestImplementation"(platform(bom))

            "implementation"(libs.findLibrary("androidx.compose.material3").get())
            "implementation"(libs.findLibrary("androidx.compose.ui.tooling.preview").get())
            "debugImplementation"(libs.findLibrary("androidx.compose.ui.tooling").get())
        }
    }
}
```

Centralizes Compose compiler version, BOM, debug tooling, and a global `compose-stability.txt` for cross-module stability hints. The plural `stabilityConfigurationFiles` API replaces the deprecated singular property (an error in Kotlin 2.4 and removed from the 2.5.0 plugin extension). The Compose BOM aligns library versions; the selected artifacts determine the required SDK and AGP. For example, Compose 1.12 requires compile SDK 37 and AGP 9 or later.

---

## Hilt Convention Plugin

`AndroidHiltConventionPlugin.kt`:

```kotlin
class AndroidHiltConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        with(pluginManager) {
            apply("com.google.devtools.ksp")
            apply("com.google.dagger.hilt.android")
        }

        dependencies {
            "implementation"(libs.findLibrary("hilt.android").get())
            "ksp"(libs.findLibrary("hilt.compiler").get())
        }
    }
}
```

Three deps; KSP-only; consistent across every module that needs DI.

---

## Custom Tasks in Convention Plugins

Convention plugins are full Kotlin code. Define custom tasks:

```kotlin
import org.gradle.api.tasks.PathSensitivity

class CodeQualityConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        // Existing tasks: lint, detekt, ktlint
        with(pluginManager) {
            apply("io.gitlab.arturbosch.detekt")
        }

        // A custom task that fails the build if any TODO comment is in main sources
        val sourceFiles = target.fileTree("src/main/kotlin") {
            include("**/*.kt")
        }
        val moduleDir = target.layout.projectDirectory.asFile
        tasks.register("checkNoTodos") {
            group = "verification"
            description = "Fails if any TODO comment exists in main sources."
            inputs.files(sourceFiles).withPathSensitivity(PathSensitivity.RELATIVE)

            doLast {
                val todos = sourceFiles
                    .flatMap { file ->
                        file.readLines().mapIndexedNotNull { i, line ->
                            if ("TODO" in line) "${file.relativeTo(moduleDir)}:${i + 1}: $line" else null
                        }
                    }
                if (todos.isNotEmpty()) {
                    throw GradleException("TODO comments found:\n${todos.joinToString("\n")}")
                }
            }
        }

        tasks.named("check") { dependsOn("checkNoTodos") }
    }
}
```

Now every module gets `./gradlew :module:check` enforcing no-TODOs. Adding this to one place affects every consumer module.

---

## Sharing Version Catalog References

Convention plugins consume `libs.versions.toml`:

```kotlin
private val Project.libs
    get() = extensions.getByType(org.gradle.api.artifacts.VersionCatalogsExtension::class.java)
        .named("libs")
```

Then:

```kotlin
dependencies {
    "implementation"(libs.findLibrary("androidx.compose.material3").get())
}
```

Critically: **the catalog is the same one consumer modules use**. Bump a version in `libs.versions.toml` and the change propagates through convention plugins + consumer modules.

---

## Enforcing Conventions via Lint Rules

Convention plugins can register custom Lint rules:

```kotlin
class AndroidLintConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        // Internal lint rules from a custom Gradle subproject
        dependencies {
            "lintChecks"(project(":lint-rules"))
        }

        // Treat lint warnings as errors in release builds
        val extension = extensions.findByType<LibraryExtension>()
        extension?.lint {
            warningsAsErrors = true
            abortOnError = true
            checkReleaseBuilds = true
            disable += "GradleDependency"
        }
    }
}
```

Combined with custom Lint rules (e.g., "no `Modifier.padding()` without `Dp` annotation"), this enforces architectural standards as code.

---

## Pre-Commit Hooks via Convention

```kotlin
class GitHooksConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) {
        if (target != target.rootProject) return
        val source = target.layout.projectDirectory.file("config/hooks/pre-commit").asFile
        // Resolve .git/hooks for worktrees/custom hooksPath in the real installer.
        val destination = target.layout.projectDirectory.file(".git/hooks/pre-commit").asFile
        target.tasks.register("installGitHooks") {
            group = "setup"
            description = "Explicitly install the repository-managed pre-commit hook"
            inputs.file(source)
            doLast {
                require(destination.parentFile.isDirectory) { "Use the repository installer for worktrees" }
                source.copyTo(destination, overwrite = true)
                check(destination.setExecutable(true))
            }
        }
    }
}
```

Resolve file locations and declare task inputs during configuration; task actions must not access a Gradle `Project` when using the configuration cache. Capture supported values such as file collections and locations (or use typed task properties), not the project itself. Test custom tasks with `--configuration-cache` twice to ensure they can both store and reuse their task graph.

Run installGitHooks explicitly during documented local setup, after reviewing the managed hook. Project plugins run after projectsLoaded; do not execute task actions manually or claim a late listener runs automatically. CI remains the enforcement boundary.

---

## Testing Convention Plugins

Treat plugins as code; test them:

```kotlin
// build-logic/convention/src/test/kotlin/AndroidLibraryConventionPluginTest.kt
class AndroidLibraryConventionPluginTest {

    @Test
    fun `applying plugin configures compileSdk`() {
        val project = ProjectBuilder.builder().build()
        project.pluginManager.apply("yourorg.android.library")
        // assertions on the project's extensions...
    }
}
```

Use `gradle-testkit` for more end-to-end tests:

```kotlin
@Test
fun `library module builds with convention applied`() {
    val testProjectDir = Files.createTempDir()
    File(testProjectDir, "build.gradle.kts").writeText("""
        plugins { id("yourorg.android.library") }
    """.trimIndent())
    
    val result = GradleRunner.create()
        .withProjectDir(testProjectDir)
        .withArguments("build")
        .withPluginClasspath()
        .build()
    
    assertEquals(TaskOutcome.SUCCESS, result.task(":build")?.outcome)
}
```

Library-author level. App-level convention plugins usually rely on the consumer modules' CI runs as the integration test.

---

## Migration Path (Existing Project)

For a multi-module project without conventions:

1. **Pick the most copy-pasted config.** Usually Android library settings.
2. **Create `build-logic/convention/` composite build.**
3. **Move the Android library config into a `Plugin<Project>`.**
4. **Apply to ONE module first**, verify it builds identically.
5. **Roll out to all library modules.**
6. **Repeat for app plugin, feature plugin, etc.**
7. **Add convention-specific concerns** (Compose, Hilt, lint) as separate plugins, composed by feature plugin.

Pace: a senior developer can migrate a 50-module project in 2–3 days. Tests catch regressions; the bulk of effort is verifying each module's behavior is preserved.

---

## Real Patterns

### Pattern 1: A "Pure Kotlin Library" Convention

```kotlin
class KotlinLibraryConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        pluginManager.apply("org.jetbrains.kotlin.jvm")
        extensions.configure<KotlinProjectExtension> {
            jvmToolchain(17)
        }
        // For shared models, validators, business logic
    }
}
```

For `:core:model`, `:core:domain`, anything that doesn't need Android.

### Pattern 2: Strict-Mode Library Convention

```kotlin
class StrictLibraryConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        pluginManager.apply("yourorg.android.library")
        
        extensions.configure<KotlinProjectExtension> {
            explicitApi()   // every public API must be explicit
        }
        
        // Even more strict than base library
    }
}
```

For SDK-style libraries within the codebase that need strict ABI control.

### Pattern 3: Per-Variant Hilt Modules

```kotlin
class HiltConventionPlugin : Plugin<Project> {
    override fun apply(target: Project) = with(target) {
        pluginManager.apply("com.google.dagger.hilt.android")
        pluginManager.apply("com.google.devtools.ksp")
        
        dependencies {
            "implementation"(libs.findLibrary("hilt.android").get())
            "ksp"(libs.findLibrary("hilt.compiler").get())
            
            // Hilt testing only for instrumentation tests
            "androidTestImplementation"(libs.findLibrary("hilt.android.testing").get())
            "kspAndroidTest"(libs.findLibrary("hilt.compiler").get()) // catalog alias for Hilt processor
            "androidTestImplementation"(libs.findLibrary("hilt.android.testing").get())
        }
    }
}
```

### Pattern 4: Gradle Build Cache Configuration

```kotlin
// A settings plugin, applied from settings.gradle.kts.
class BuildCacheConventionPlugin : Plugin<Settings> {
    override fun apply(settings: Settings) = with(settings) {
        buildCache {
            local { isEnabled = true }
            remote<HttpBuildCache> {
                url = java.net.URI.create("https://cache.yourorg.internal")
                isPush = System.getenv("CI") == "true"
            }
        }
    }
}
```

---

## Failure Modes

| Symptom | Cause | Fix |
|---|---|---|
| `Plugin not found: yourorg.android.library` | Plugin ID typo or missing register | Verify `gradlePlugin.plugins.register("...")` matches |
| Convention plugin not applying to modules | Forgot `includeBuild("build-logic")` in root settings | Add to `pluginManagement` block |
| `Could not resolve all dependencies` | Convention plugin uses libs.versions.toml not visible | Make sure `versionCatalogs` is configured in `build-logic/settings.gradle.kts` |
| Plugin compiles but task fails at apply time | `target.extensions.configure<X>` called before extension registered | Use `pluginManager.withPlugin(...) { ... }` to defer |
| Different modules get different `compileSdk` | Some modules opt out by overriding after `apply` | Be intentional about override-vs-shared config |
| Build time increases after convention plugin migration | Plugin configures expensive things unconditionally | Use `pluginManager.apply` with care; avoid eager configuration |
| Sync fails: `Cannot compare against project property` | Wrong DSL (e.g., `project.objects.directoryProperty()` vs `layout.projectDirectory`) | Use modern provider/lazy property APIs |
| KSP compatibility warning everywhere | KSP, Kotlin, AGP, Gradle, or a processor combination is unsupported | Check current compatibility notes; pin the independently versioned KSP release and upgrade the tested toolchain together |
| `Plugin uses unsupported APIs` warning | Using deprecated Gradle APIs | Migrate to current Gradle API equivalents |
| `apply(plugin = "...")` order issue | Inter-plugin dependencies | Use `pluginManager.withPlugin("X") { ... }` to wait |
| Plugin in `build-logic` can't access `libs.versions.toml` | Catalog not configured for composite build | Configure in `build-logic/settings.gradle.kts` |
| Custom task doesn't run | Forgot to wire into `check`/`build` | `tasks.named("check") { dependsOn(...) }` |
| `kotlin-dsl` plugin missing | New `convention` module without it | Add `id("kotlin-dsl")` to `build-logic/convention/build.gradle.kts` |
| `ProjectBuilder` test fails: cannot apply Android plugin | `ProjectBuilder` doesn't load AGP | Use `GradleRunner` for full integration tests |
| Lint warnings increase after convention plugin | Stricter defaults | Either fix warnings or relax convention temporarily |
| Pre-commit hook installed but not running | File permissions on `.git/hooks/pre-commit` | `chmod +x` after writing |

---

## Common Pitfalls

- **Single mega-plugin that does everything.** Becomes a maintenance nightmare; consumers can't opt out of pieces. Split per concern (library / compose / hilt / lint).
- **Hard-coded version strings inside the plugin.** Defeats the purpose. Always read from `libs.versions.toml`.
- **Configuration-time work in `apply()`.** Heavy I/O at apply slows every build's configuration phase. Defer with `tasks.register`.
- **Not testing the plugin.** A bad plugin breaks every module's build. Test at least the happy path.
- **Single-purpose plugins that one module uses.** Just put the config in that module's `build.gradle.kts`.
- **Embedding plugin logic in `settings.gradle.kts`.** Hard to debug. Use `build-logic`.
- **Forgetting to add `kotlin-dsl` plugin to convention module.** No Kotlin DSL inside the plugin code.
- **Conventional plugin without convention name.** Use `yourorg.android.feature`, not `feature`. Avoids name collisions.
- **Plugins that depend on plugins from the same convention build.** Possible but fragile; prefer composition via `pluginManager.apply` calls.

---

## Probing Questions

1. Why do convention plugins live in `build-logic/` instead of `buildSrc/`? What's the difference?
2. Walk through what happens when Gradle sees `id("yourorg.android.feature")` in a module's `build.gradle.kts`.
3. A feature module needs Android library + Hilt + Compose. Sketch the plugin composition.
4. How do convention plugins access `libs.versions.toml`?
5. You want to enforce `explicitApi()` on certain library modules. How do you structure plugins for this?
6. A custom task in a convention plugin needs to run as part of `./gradlew :module:check`. How do you wire it?
7. Compose Compiler metrics opt-in via environment variable — sketch the plugin code.
8. What's the trade-off between "one big convention plugin" and "many small composable plugins"?
9. Migrating from `buildSrc` to `build-logic` composite build — walk through the migration.
10. A convention plugin works locally but fails on CI. Common causes?
11. How would you test that a convention plugin correctly configures `compileSdk = 37`?
12. Pre-commit hooks installed via convention plugin — when's this useful, when's it overkill?

## Answer Key

1. **Why do convention plugins live in `build-logic/` instead of `buildSrc/`? What's the difference?**
   `buildSrc` invalidates the build cache for the entire project whenever any code inside it changes, leading to massive recompilations. `build-logic/` is an included composite build, which behaves like an external dependency, caching much more effectively and preventing full-project cache misses.
2. **Walk through what happens when Gradle sees `id("yourorg.android.feature")` in a module's `build.gradle.kts`.**
   Gradle resolves the plugin ID to the `AndroidFeatureConventionPlugin` implementation class in the `build-logic` composite build. It then executes the plugin's `apply(target: Project)` function, which sequentially applies underlying plugins (like library, Hilt, Compose), configures their extensions with standard defaults (like SDK versions, compile options), and adds standard dependencies to the project block.
3. **A feature module needs Android library + Hilt + Compose. Sketch the plugin composition.**
   ```kotlin
   class AndroidFeatureConventionPlugin : Plugin<Project> {
       override fun apply(target: Project) = with(target) {
           with(pluginManager) {
               apply("yourorg.android.library")
               apply("yourorg.android.hilt")
               apply("yourorg.android.compose")
           }
       }
   }
   ```
4. **How do convention plugins access `libs.versions.toml`?**
   They access it by retrieving the `VersionCatalogsExtension` from the `Project` extensions, typically wrapped in a helper extension function like `project.extensions.getByType<VersionCatalogsExtension>().named("libs")`.
5. **You want to enforce `explicitApi()` on certain library modules. How do you structure plugins for this?**
   Create a dedicated `StrictLibraryConventionPlugin` that applies the base `yourorg.android.library` plugin and then configures the `KotlinProjectExtension` to enable `explicitApi()`. Opt-in modules apply this strict plugin instead of the base one.
6. **A custom task in a convention plugin needs to run as part of `./gradlew :module:check`. How do you wire it?**
   Register the custom task using `tasks.register("myTask") { ... }`, then find the existing `check` task and add a dependency to it: `tasks.named("check") { dependsOn("myTask") }`.
7. **Compose Compiler metrics opt-in via environment variable — sketch the plugin code.**
   ```kotlin
   if (System.getenv("ENABLE_COMPOSE_METRICS") == "true") {
       extensions.configure<ComposeCompilerGradlePluginExtension> {
           metricsDestination.set(rootProject.layout.buildDirectory.dir("compose-metrics/${project.name}"))
           reportsDestination.set(rootProject.layout.buildDirectory.dir("compose-metrics/${project.name}"))
       }
   }
   ```
8. **What's the trade-off between "one big convention plugin" and "many small composable plugins"?**
   One big plugin forces all modules to inherit heavy configuration (e.g., Compose, Room, Hilt) even if they don't need it, slowing down the build and breaking boundaries. Small composable plugins allow granular opt-in, maintaining strict dependencies and faster builds, though they require maintaining a slightly larger plugin API surface.
9. **Migrating from `buildSrc` to `build-logic` composite build — walk through the migration.**
   Rename the `buildSrc` directory to `build-logic`. In `settings.gradle.kts` of the root project, add `pluginManagement { includeBuild("build-logic") }`. In `build-logic/settings.gradle.kts`, configure the repositories and version catalog. Update plugin IDs and verify that modules now resolve the plugins from the composite build.
10. **A convention plugin works locally but fails on CI. Common causes?**
   Common causes include environment variable differences (e.g., relying on local `ANDROID_HOME` or custom env vars not present in CI), file path issues (case sensitivity on Linux CI vs macOS locally), or ignoring the remote build cache configurations that are specifically applied in CI.
11. **How would you test that a convention plugin correctly configures `compileSdk = 37`?**
   Use `ProjectBuilder` in a unit test: create a mock project, apply the convention plugin, retrieve the `LibraryExtension`, and assert `assertEquals(37, extension.compileSdk)`.
12. **Pre-commit hooks installed via convention plugin — when's this useful, when's it overkill?**
    A documented opt-in setup task can install a reviewed local hook. It does not run automatically in every clone, and local hooks do not replace CI. Keep lifecycle registration in the correct phase and let Gradle execute task actions.

---

## Further Reading

- [`ksp.md`](ksp.md) — KSP plugin applied from a convention plugin.
- [`multi-module.md`](multi-module.md) — convention plugins per module type.
- [`gradle-and-build-systems.md`](gradle-and-build-systems.md) — Gradle fundamentals.
- [`../architecture/modularization-strategies.md`](../architecture/modularization-strategies.md) — module taxonomy convention plugins enforce.
- [`../data-and-di/hilt-vs-koin-vs-manual-di.md`](../data-and-di/hilt-vs-koin-vs-manual-di.md) — Hilt plugin setup.
- [`../compose/stability.md`](../compose/stability.md) — Compose Compiler metrics via convention plugin.
- [`../../platform-engineering/build-graph-scaling.md`](../../platform-engineering/build-graph-scaling.md) — convention plugins as platform.
- [`../../platform-engineering/internal-developer-platforms.md`](../../platform-engineering/internal-developer-platforms.md) — convention plugins as IDP foundation.
- [`../../platform-engineering/library-versioning.md`](../../platform-engineering/library-versioning.md) — `libs.versions.toml` integration.
- [Gradle — Convention plugins guide](https://docs.gradle.org/current/userguide/sharing_build_logic_between_subprojects.html) — official.
- [Now in Android — `build-logic/`](https://github.com/android/nowinandroid/tree/main/build-logic) — Google's canonical reference.
- [Kotlin DSL — Sample projects](https://github.com/gradle/kotlin-dsl-samples) — community samples.

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/build/releases/agp-9-0-0-release-notes)
- [Primary documentation or owning implementation](https://developer.android.com/training/dependency-injection/hilt-testing)
- [Primary documentation or owning implementation](https://docs.gradle.org/current/userguide/build_cache.html)
- [Primary documentation or owning implementation](https://docs.gradle.org/current/userguide/build_lifecycle.html)
- [Primary documentation or owning implementation](https://docs.gradle.org/current/userguide/task_configuration_avoidance.html)
- [Compose setup: compiler and dependency requirements](https://developer.android.com/develop/ui/compose/setup-compose-dependencies-and-compiler)
- [Strong skipping](https://developer.android.com/develop/ui/compose/performance/stability/strongskipping)
- [Kotlin 2.4 compatibility guide](https://kotlinlang.org/docs/compatibility-guide-24.html)
- [Configuration cache requirements: avoid Project at execution time](https://docs.gradle.org/current/userguide/configuration_cache_requirements.html#config_cache:requirements:use_project_during_execution)
- [Kotlin 2.5.0 Compose compiler plugin extension](https://github.com/JetBrains/kotlin/blob/v2.5.0/libraries/tools/kotlin-compose-compiler/src/common/kotlin/org/jetbrains/kotlin/compose/compiler/gradle/ComposeCompilerGradlePluginExtension.kt)
