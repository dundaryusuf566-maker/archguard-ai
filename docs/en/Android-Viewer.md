# Android viewer

ArchGuard Viewer is a read-only Android app for ArchGuard JSON reports. A reviewer can open the result of a pull request check on a phone: the result, the contract findings with their impact path, the architecture violations and the team priorities. The app changes nothing and has no internet permission.

## What it shows

| Screen | Contents |
|---|---|
| Reports on this phone | Every report opened so far, with its result, number of findings and violations, and when it was opened. Remove a report with the bin button; the original file is not touched. |
| Overview | Result, contract findings, dependency compliance score, affected services, architecture violations, a coverage warning when links could not be resolved, the ADR and policy. |
| Contract findings | Field and kind of change (Tur 6d: type, allowed values, constraint, new required field, closed schema, Protobuf field number, …), the detail (`string → integer`), the side it breaks (existing consumers, old events), the compatibility mode and a note when the mode lets it through, what to do, contract, rule, the services that read the field directly, the impact path by degree, and the source lines (file:line) of producers and consumers. SQS, SNS, Kinesis, Pub/Sub, NATS, Event Hubs and Service Bus names shown readably. |
| Architecture | Score bar, links and noncompliant links, coverage, each violation (layer, cycle, forbidden link, service without a layer) with its path and evidence, then every link. Evidence is two-sided: the code line and the configuration line that made the link (e.g. `compose.yaml:6`); for an event, publisher and subscriber with how the topic name was resolved (written in code, constant in the service, deployment configuration, default in code, Spring property). RabbitMQ topics read as "RabbitMQ exchange → key" or "RabbitMQ queue". |
| Coverage | References and topics that could not be resolved, with the reason (topic built at run time, variable with no value in the configuration, unreadable value, constant with more than one value) and the expression; topics without a publisher; targets outside the services (a database, a cache, a third-party service) with their code and configuration lines. |
| Teams | Teams by review priority (P1 first), with each service's score and criticality. |

The app follows the phone's language (English or Turkish; Android 13 and newer also offer a per-app language setting) and its light or dark theme. Text scales with the system font size, every button has a TalkBack label, and the layout works in both orientations.

## Getting a report

```
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --json-out report.json
```

Send `report.json` to the phone (mail, chat, a file manager, a downloaded CI artifact). Then either tap **Open report** and pick the file, or choose ArchGuard Viewer in the Android share sheet or "Open with" list. **Sample reports** adds five reports and opens the first: the English storefront demo (`archguard demo --storefront`: four services in Go, Python, TypeScript and Kotlin on one Kafka topic; a type change, narrowed currencies and a postal code made optional, each with the line that reads the field and the team to tell), Tur 6d's contract changes report (narrowed allowed values, a type change, a new required field; FULL mode), two produced by `python tools/project.py demo` (a removed contract field; a layer violation with a dependency cycle) and one produced with `--config-root` on dynamic topics (a layer violation opened by configuration, a Kafka topic resolved through a constant and an environment variable, a RabbitMQ exchange and queue, two topics that cannot be resolved, a cache).

## Installing

- **Android Studio:** open the `android/` folder and press Run. Android Studio downloads Gradle 9.7.1 and the Android libraries on the first sync.
- **Command line:** in `android/`, `./gradlew assembleDebug` (Windows: `gradlew.bat assembleDebug`) with `ANDROID_HOME` or a `local.properties` pointing at the Android SDK. The APK is written to `app/build/outputs/apk/debug/`.
- **CI:** every CI run builds the debug APK, runs the unit tests and Android lint, and keeps the APK as the `android-viewer` artifact.
- **Screenshot tests (Tur 7):** `./gradlew testDebugUnitTest` also walks through the app with Robolectric (home, sample reports, the storefront report, its findings and teams, back to the list) in English light, English dark, Turkish and 1.5× text. Each screen is checked for the storefront findings and teams and saved as a PNG in `app/build/outputs/screenshots/`; CI keeps them as the `android-screenshots` artifact. Robolectric draws the real Compose screens on the JVM; it is not a phone or an emulator.

## Locked dependencies

Every dependency Gradle resolves, including the plugin classpath, is pinned in `app/gradle.lockfile` and `buildscript-gradle.lockfile`; a build that would resolve another version in a locked configuration fails. Tests, lint and the debug build are locked now. The release build's configurations are not in the file yet; CI writes them and adds them to the `android-viewer` artifact. After changing a version, refresh them with `./gradlew testDebugUnitTest lintDebug assembleDebug assembleRelease --write-locks` and commit the lockfiles. When the lockfiles are missing, CI writes them and adds them to the `android-viewer` artifact.

## Signed release

The `Android release` workflow (Actions → Android release → Run workflow, and on every `v*` tag) builds a release APK signed with your key, checks the signature with `apksigner` and keeps the APK, its SHA-256 and the certificate fingerprint as the `android-release` artifact; on a tag it adds them to the GitHub Release. The key never enters the repository. Make it once, on your own computer (JDK `keytool`; PowerShell shown):

```powershell
keytool -genkeypair -v -keystore $HOME\archguard-release.jks -alias archguard -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=ArchGuard Viewer"
[Convert]::ToBase64String([IO.File]::ReadAllBytes("$HOME\archguard-release.jks")) | gh secret set ARCHGUARD_KEYSTORE_BASE64 -R dundaryusuf566-maker/archguard-ai
gh secret set ARCHGUARD_KEYSTORE_PASSWORD -R dundaryusuf566-maker/archguard-ai
gh secret set ARCHGUARD_KEY_ALIAS -R dundaryusuf566-maker/archguard-ai --body archguard
gh secret set ARCHGUARD_KEY_PASSWORD -R dundaryusuf566-maker/archguard-ai
```

`gh secret set` without `--body` asks for the value, so the password is not left in the shell history. Keep the `.jks` file and its passwords in a password manager: an app signed with a lost key can only be replaced by uninstalling it. Without the secrets the workflow stops with a message and builds nothing. Every signed build gets the run number as its version code, so it installs over the previous one.

Requirements: Android 8.0 (API 26) or newer on the phone; JDK 17 or newer to build (Android Studio brings its own).

## Data protection

- Opened reports are copied into the app's private storage, which other apps cannot read. The manifest keeps them out of cloud backups and device-to-device transfer.
- The app declares no permissions. It reads only the file you pick or share with it, and never uses the network.
- A file larger than 20 MB, or one that is not an ArchGuard report, is refused.
- A report can contain service, team and file names from your code (see [Data processing](Data-Processing.md)). Remove a report from the app when you no longer need it, or uninstall the app to remove all of them.

## Limits

- Read-only by design: no approving, commenting or changing a pull request from the phone.
- It reads the JSON report of `archguard.py` (format version 1), including workspace reports. It does not read SARIF, the Markdown PR comment or the HTML pages.
- Finding texts inside a report stay in the language of the run that wrote it; the storefront sample uses English data, the older samples the Turkish team names of the pilot data.
- The app is not on Google Play. A signed APK needs the four secrets above; the debug APK from CI is unsigned for release purposes (debug key).
- Dependencies are locked (Tur 7, except the release build) but not verified against checksums (no `verification-metadata.xml`), and the wrapper does not pin the Gradle distribution checksum. The SBOM lists the direct Android dependencies.
- The Kotlin model and storage code were compiled and unit-tested locally; the Compose screens are compiled, linted, packaged and walked through with Robolectric by CI. A physical phone was not tried by the maintainer before release.
