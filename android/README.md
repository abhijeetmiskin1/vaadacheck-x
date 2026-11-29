# VaadaCheck X for Android

This native Kotlin and Jetpack Compose milestone runs on the device. It keeps the case database and copied agreement pages in app-private storage, disables backup and device transfer of that data, and declares no internet or broad storage permission.

## Build and install locally

Use JDK 17, Android SDK platform 34 and Build Tools 34.0.0. Set `JAVA_HOME` and `ANDROID_HOME` to those installations, then run from the repository root:

```sh
cd android
./gradlew :app:assembleDebug :app:testDebugUnitTest
adb -s <authorized-device-id> install -r app/build/outputs/apk/debug/app-debug.apk
```

Gradle's first dependency resolution uses the documented plugin and package repositories. Once the cache is populated, add `--offline` to build without downloads. The debug APK uses normal local Gradle debug signing. It is intended for local verification.

## Workflow

- Choose English or Hindi and start or reopen a local case.
- Type or review a voice draft, then explicitly confirm each typed amount or selected condition.
- Use CameraX to capture pages or the system file picker to copy a PDF or image. Review the original and revised documents independently, then enter a quotation and structured value from a specific page.
- See what was reported, what the reviewed document says, and whether the citizen identified the written term. Use the local offline device voice for explanations when installed.
- Compare versions and export a text receipt to a user-selected location. Case deletion removes the app's private copies.

## Scope

The Android comparison covers explicitly entered values for principal, processing fee, insurance, and administration fee. It checks shared fixture outcomes for matched, contradicted, conditional, unclear, missing, extra and revised terms. Evidence quotes and conditions are entered by the reviewer after viewing the page. Free-text claim extraction, document text extraction, OCR, and natural-language teach-back are desktop capabilities outside this milestone.

Speech input uses Android's on-device provider with a verified installed target language on Android 13 or newer. It has an editable keyboard fallback and saves no raw audio. No Whisper binary or model weights are bundled. The desktop Tiny weights use CTranslate2 and require a separately verified compatible artifact and runtime for native Whisper on Android. Hindi and mixed Hindi–English recognition accuracy still needs device verification. Speech output only selects an installed offline voice for the chosen language. Device audio audibility requires a person to verify it.

The build uses the existing SDK rather than adding another platform or emulator image. [AGP 8.7 compatibility](https://developer.android.com/build/releases/agp-8-7-0-release-notes) and [Gradle JVM support](https://docs.gradle.org/current/userguide/compatibility.html) document this toolchain. [Android on-device recognition](https://developer.android.com/reference/android/speech/SpeechRecognizer), [TTS voice capabilities](https://developer.android.com/reference/android/speech/tts/Voice) and [PDF page APIs](https://developer.android.com/reference/android/graphics/pdf/PdfRenderer.Page) document the platform boundaries.
