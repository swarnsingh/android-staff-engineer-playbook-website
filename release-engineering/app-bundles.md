# Release Engineering: Android App Bundles (AAB)

> Why Play accepts `.aab` not `.apk`, what splits Play generates from the bundle, and how to ship dynamic delivery without breaking offline installs or testing.

---

## 1. AAB vs APK

An `.apk` is the final installer: code + resources for a specific ABI, screen density, and language. An `.aab` is your bundle of all of those — Play uses it to *generate* per-device APKs at download time.

| Aspect | APK | AAB |
|---|---|---|
| Contains | Per-device build | All variants in one |
| Distributed to user | Yes (directly) | Never (Play generates per-device APK from it) |
| Size on download | Full APK | Only what device needs (Savings depend on the universal APK baseline and targeting) |
| Signing | You sign final APK | You sign bundle; Play re-signs the generated APK |
| Required by Play | No | Yes (since Aug 2021 for new apps) |
| Side-loadable | Yes | No (via `bundletool` only) |

The size win is the main pitch. A "universal" APK with all densities, ABIs, and languages might be 80 MB; the AAB-generated device-specific APK is 30-50 MB.

---

## 2. Building An AAB

```kotlin
// app/build.gradle.kts
android {
    bundle {
        language { enableSplit = true }    // one locale per device
        density  { enableSplit = true }    // one density per device
        abi      { enableSplit = true }    // one ABI per device
    }
}
```

```bash
./gradlew :app:bundleRelease
# Output: app/build/outputs/bundle/release/app-release.aab
```

The AAB is a ZIP-like format containing:

```mermaid
flowchart TD
    bundle["app-release.aab"] --> base["base/<br/>always installed"]
    base --> manifest["manifest/AndroidManifest.xml"]
    base --> dex["dex/"]
    base --> resources["res/"]
    base --> native["lib/{abi}/"]
    base --> assets["assets/"]
    bundle --> feature["dynamic-feature-foo/<br/>optional dynamic feature"]
    bundle --> config["BundleConfig.pb<br/>split configuration"]
```

---

## 3. Splits Play Generates

Play's Dynamic Delivery slices the bundle along three axes:

| Split type | Examples | What user gets |
|---|---|---|
| **Language** | `values-en`, `values-es`, `values-ar` | Resources matching device locale |
| **Density** | `drawable-mdpi/hdpi/xhdpi/xxhdpi` | One density bucket |
| **ABI** | `armeabi-v7a`, `arm64-v8a`, `x86_64` | One CPU architecture |

A Pixel 7 (arm64, xxhdpi, en-US) downloads only `base + en + xxhdpi + arm64-v8a`. The bundle on Play has all variants; only the relevant slice ships.

> **Verify with bundletool.** `bundletool build-apks --bundle=app.aab --output=app.apks` produces a `.apks` ZIP — extract it and inspect what device-class APKs were generated.

---

## 4. Dynamic Feature Modules

Ship features as separate downloadable modules — installed on demand or conditionally based on device class.

```kotlin
// settings.gradle.kts
include(":app", ":feature:premium", ":feature:onboarding-rich")
```

The example uses a version-catalog alias. Define it before copying the module snippet:

```toml
# gradle/libs.versions.toml
[versions]
android-compileSdk = "36"
```

```kotlin
// feature/premium/build.gradle.kts
plugins {
    id("com.android.dynamic-feature")
    // AGP 9+ provides built-in Kotlin; do not also apply kotlin-android.
}

android {
    namespace = "com.example.feature.premium"
    compileSdk = libs.versions.android.compileSdk.get().toInt()
    defaultConfig { minSdk = 26 }
}

dependencies {
    implementation(project(":app"))            // dynamic feature depends on app, not vice versa
    implementation(libs.androidx.core)
}
```

```xml
<!-- feature/premium/src/main/AndroidManifest.xml -->
<manifest xmlns:dist="http://schemas.android.com/apk/distribution">
    <dist:module
        dist:instant="false"
        dist:title="@string/premium_title">
        <dist:delivery>
            <dist:on-demand />
        </dist:delivery>
        <dist:fusing dist:include="true" />
    </dist:module>
</manifest>
```

| Delivery mode | When installed |
|---|---|
| `on-demand` | App requests download at runtime |
| `install-time` | At app install, included by default |
| `conditional` | Install-time, but only on devices meeting criteria (min SDK, RAM, country) |

Play Instant is historical, not a current delivery mode: from December 2025, Play stopped publishing and serving Instant Apps and its Instant APIs stopped working. The non-instant declaration `dist:instant="false"` above is valid historical markup, not an offer of Instant delivery; ordinary dynamic features remain supported. Use regular installed apps and deep links for onboarding.


```kotlin
// Request on-demand install
class PremiumModuleInstaller @Inject constructor(
    @ApplicationContext private val context: Context,
) {
    private val manager = SplitInstallManagerFactory.create(context)

    suspend fun installPremium(): Boolean = suspendCancellableCoroutine { cont ->
        val request = SplitInstallRequest.newBuilder()
            .addModule("premium")
            .build()
        manager.startInstall(request)
            .addOnSuccessListener { cont.resume(true) {} }
            .addOnFailureListener { cont.resume(false) {} }
    }
}
```

After installation, the new module's classes are available via `SplitCompat` integration in your `Application` and `Activity` base classes.

---

## 5. Asset Packs (Large Assets, Out of the Base APK)

For games or apps whose assets would push the base module past its download limit, asset packs separate them from the binary:

```kotlin
// asset_pack/build.gradle.kts
plugins { id("com.android.asset-pack") }

assetPack {
    packName.set("game_levels")
    dynamicDelivery {
        deliveryType.set("on-demand")    // or "install-time", "fast-follow"
    }
}
```

Play evaluates compressed download size, not the raw `.aab` file size. At the time of writing, the compressed base module generated from an app bundle is limited to 500 MB and the cumulative compressed download delivered to one device can be up to 4 GB. Asset-pack and feature-delivery limits can change independently, so check the official App Bundle FAQ while designing the module graph and keep a margin below the published limits.

---

## 6. Conditional Delivery

```xml
<dist:module>
    <dist:delivery>
        <dist:install-time>
            <dist:conditions>
                <dist:device-feature dist:name="android.hardware.camera.ar" />
                <dist:min-sdk dist:value="28" />
                <dist:user-countries dist:exclude="false">
                    <dist:country dist:code="US" />
                    <dist:country dist:code="GB" />
                </dist:user-countries>
            </dist:conditions>
        </dist:install-time>
    </dist:delivery>
</dist:module>
```

Useful for:
- AR features only for AR-capable devices.
- Country-specific compliance modules.
- High-RAM-only features.

---

## 7. Testing AAB Builds Locally (bundletool)

Side-loading an AAB on a device is a two-step process:

```bash
# Generate the device-specific APKs from the AAB
bundletool build-apks \
  --bundle=app/build/outputs/bundle/release/app-release.aab \
  --output=local.apks \
  --connected-device \
  --ks=local-test-key.jks \
  --ks-pass=pass:$KS_PASS \
  --ks-key-alias=local-test \
  --key-pass=pass:$KEY_PASS

# Install on the connected device
bundletool install-apks --apks=local.apks
```

`--connected-device` tells bundletool to pick splits matching the attached device. For testing a specific device class:

```bash
bundletool build-apks \
  --bundle=app.aab \
  --output=mid-tier-emerging-market.apks \
  --device-spec=device-specs/mid-tier-emerging-market.json
```

```json
{
  "supportedAbis": ["armeabi-v7a"],
  "supportedLocales": ["pt-BR"],
  "screenDensity": 320,
  "sdkVersion": 28
}
```

Device-spec APK sets are a practical way to reproduce configuration-specific failures such as “works on a flagship, fails on a lower-tier device.” Keep representative specs in source control and test them alongside at least one real or virtual device path.

---

## 8. AAB Size Gates In CI

```bash
# Writes CSV with MIN/MAX compressed download sizes in bytes by default
bundletool get-size total --apks=local.apks
```

```
MIN,MAX
25000000,41000000
```

By dimension:

```bash
bundletool get-size total --apks=local.apks --dimensions=SDK,ABI,LANGUAGE
```

CI gate: fail the build if any device class crosses a threshold:

```python
# scripts/check_download_size.py
import csv
import io
import subprocess


def maximum_download_bytes(output: str) -> int:
    reader = csv.DictReader(io.StringIO(output))
    if (reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames) or
            not {"MIN", "MAX"} <= set(reader.fieldnames)):
        raise ValueError("Missing bundletool MIN/MAX columns")
    maxima = []
    for row in reader:
        if (None in row or row.get("MIN") is None or row.get("MAX") is None or
                not row["MIN"].isdigit() or not row["MAX"].isdigit()):
            raise ValueError("Malformed byte-size row")
        minimum, maximum = int(row["MIN"]), int(row["MAX"])
        if minimum > maximum:
            raise ValueError("Inverted size range")
        maxima.append(maximum)
    if not maxima:
        raise ValueError("No size rows")
    return max(maxima)


if __name__ == "__main__":
    # Do not pass --human-readable-sizes; this gate requires raw bytes.
    report = subprocess.run(["bundletool", "get-size", "total", "--apks=local.apks"],
                            check=True, capture_output=True, text=True).stdout
    if maximum_download_bytes(report) > 50_000_000:  # example 50 MB decimal budget
        raise SystemExit("Maximum device download exceeds 50 MB budget")
```

Pin bundletool, check its CSV format and fail on tool/parser errors. An archive generated only for one connected device cannot establish the maximum over the full supported fleet; generate the required device/configuration coverage and apply cohort budgets separately.



### Size budget matrix

Use multiple device specs, not one global max. A flagship `arm64` English install and a low-end `armeabi-v7a` install can have different risk profiles.

| Device class | Example budget | Why |
|---|---|---|
| Low-end emerging market | 35 MB max download | Install conversion and storage pressure |
| Mid-tier global | 50 MB max download | Default product budget |
| High-end flagship | 65 MB max download | More native/high-density assets acceptable |
| Internal universal APK | No product budget | QA artifact only; never compare to user download |

For every regression, store:
- AAB size.
- Generated APK size by device spec.
- Top growing files/modules.
- Owning team.
- Whether the feature is base, install-time, conditional, or on-demand.

This is how app size becomes governable instead of emotional.

---

## 9. ABI and Density — Sanity Checks

```kotlin
android {
    bundle { abi { enableSplit = true } }
    splits { abi { isEnable = false } }   // bundle handles this, not legacy splits
}
```

`splits { abi { isEnable = true } }` is the OLD per-APK split mechanism. With AAB, leave it disabled.

For native libraries (`.so` files), audit what ABIs you actually ship:

```bash
unzip -l app-release.aab | grep '\.so$' | awk -F/ '{print $3}' | sort -u
# Expect: arm64-v8a, armeabi-v7a (drop x86 unless you support emulators in distribution)
```

---

## 10. The Universal APK (Internal Distribution Only)

For internal QA on heterogeneous devices, generate a universal APK:

```bash
bundletool build-apks --bundle=app-release.aab --output=universal.apks --mode=universal
unzip -p universal.apks universal.apk > universal.apk
```

This APK works on any device matching min-SDK. Never ship to Play — defeats the point. Use only for:
- QA on devices Play won't accept (special-purpose hardware).
- Side-load to enterprise distribution outside Play.
- Forensic reproducibility.

---

## 11. Common Pitfalls

- **Treating dynamic features as optional after launch.** Once shipped, removing a dynamic feature requires version bump + manifest cleanup. Plan splits at design time.
- **Not testing on low-tier device-spec.** Flagship devs see a tiny APK; mid-tier emerging market may see 45 MB and break update budgets.
- **Forgetting `SplitCompat`.** Without `SplitCompatApplication` and `SplitCompat.install(Activity)`, freshly-installed dynamic modules don't work until process restart.
- **Asset packs with on-demand delivery but no UX for download progress.** Users wonder why nothing happens.
- **`splits` block and `bundle` block both enabled.** Conflicting — pick one.
- **Disabling language splits to ship all locales.** Wastes per-device size unless you support runtime language switching.
- **Universal APK leaking to Play.** Configure `play { artifactDir }` to point only to AAB, never universal APK.
- **No size budget gate in CI.** Bundles grow silently. Set a per-device-class budget.
- **Unrecorded tool versions.** Pin and validate bundletool, AGP and Build Tools inputs; their version numbers need not be identical.

---

## 12. Further Reading

- [Google Play Instant retirement](https://developer.android.com/topic/google-play-instant) — December 2025 service end.

- [bundletool CSV output implementation](https://github.com/google/bundletool/blob/master/src/main/java/com/android/tools/build/bundletool/model/utils/GetSizeCsvUtils.java).

- [Android Developers — App Bundles overview](https://developer.android.com/guide/app-bundle) — official.
- [App Bundle FAQ and current size limits](https://developer.android.com/guide/app-bundle/faq) — verify Play requirements and compressed-download limits.
- [bundletool](https://developer.android.com/tools/bundletool) — local AAB inspection.
- [Dynamic delivery](https://developer.android.com/guide/playcore/feature-delivery) — Play Feature Delivery API.
- [Asset delivery](https://developer.android.com/guide/playcore/asset-delivery) — large assets.
- [SplitCompat](https://developer.android.com/reference/com/google/android/play/core/splitcompat/SplitCompat) — runtime support for dynamic features.

---

> **In short:** use AAB for Play delivery, enable appropriate language/density/ABI splits, choose dynamic features and asset packs from product and delivery constraints, test generated APK sets against representative device specs, and gate compressed per-device download size in CI.
