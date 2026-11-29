# Current Android source

The Android archive restoration reintroduced third-party code for capture, OCR, translation, the floating overlay and settings. The reference revision for the comparison was `2e4e692f1736fdb6479d761833c508ea3fa208e5`. [Restoration history](ANDROID_ARCHIVE_RESTORATION.ru.md)

The November 28 baseline contained 277 matching Kotlin files among 407 common paths. The comparison normalizes line endings, mapped package names and the application's dated modification comment. It found 354 matches in the October import (`1425c14`) and 282 before the November 28 picker changes. A separate check identified 103 further files sharing at least 25 nonempty lines and 70% of the earlier file. These counts describe the checkout before the subsequent module replacements.

On November 29, the last 33 fully matching Kotlin files were reimplemented. The repeat comparison found zero full matches among the 407 common paths. All 86 original partial matches were reviewed individually. Of these, 63 still share at least 25 nonempty lines and at least 70% of the reference file. Significant application logic remains in settings, screen capture, translation and overlays. [Per-file Android review](ANDROID_SOURCE_REVIEW.ru.md)

The Android assets include the [Apache License 2.0](../app/src/main/assets/third_party_notices/LICENSE). Additional libraries, artwork and downloadable models retain their individual terms.

The baseline comparison found 38 matching non-Kotlin files, including overlay drawables and three ONNX models. The Android overlay now uses newly drawn icons. The MiMo reference recordings use locally synthesized speech. Model binaries and provider licenses retain their upstream provenance. [Voice reference inputs and generation](ANDROID_VOICE_STUDIO.md#bundled-mimo-reference-audio)

The Android source uses project implementations for the Google, Baidu Fanyi, Volcengine, DeepL and Tencent translation adapters, the in-memory translation cache and raw Shizuku frame decoding. The Baidu and Volcengine wire protocols, Tencent signing and cache draw on the project checkpoint `1d17a83`. The OCR mask dilation, per-channel median, frame sampling and page stability algorithms have regression coverage. Real Android tests exercise capture rotation and bitmap repair coordinates. Some restored modules are still being replaced. Their licenses continue to apply.

## Historical rewrite through `1d17a83`

The following record applies to the earlier independently implemented checkpoint, before the archive restoration.

The owner authorized reuse of Click’n’Translate visual identity, interface inspiration, settings concepts and characters in this conversation on 2026-10-24. Production screen/component code was written independently. Preserved materials are static brand images, not executable application code.

- Chester, Doc, Pancake, Lola and Raf PNGs: repository Android commit `05493e6`, `app/src/main/res/drawable-nodpi/companion_*.png`, with the project's provenance in `docs/android-1.8.2.md` at that commit.
- Bubu, Mochi and Momo: Android commit `bbbee4b`, same resource directory; generation provenance in that commit's `docs/android-preview-v2-artwork.md`.
- The compact CT vector was newly authored in `brand_mark.xml` for this project.
- Expected public signing certificate: Android 1.8.2 repository certificate, independently compared to the SHA-256 supplied by the owner. No signing private key was copied into the repository or generated.

Independent technical references:

- [Android MediaProjection](https://developer.android.com/media/grow/media-projection) — consent, foreground service, single VirtualDisplay and resize callbacks.
- [Android application overlays](https://developer.android.com/reference/android/view/WindowManager.LayoutParams#TYPE_APPLICATION_OVERLAY).
- [ML Kit text recognition](https://developers.google.com/ml-kit/vision/text-recognition/v2/android) and [supported scripts](https://developers.google.com/ml-kit/vision/text-recognition/v2/languages).
- [ML Kit on-device translation](https://developers.google.com/ml-kit/language/translation/android) and [model management](https://developers.google.com/ml-kit/language/translation/android#manage_translation_models_explicitly).
- [Tesseract4Android](https://github.com/adaptech-cz/Tesseract4Android), independent maintained Android integration; [official Tesseract models](https://github.com/tesseract-ocr/tessdata_fast).
- [Google Cloud Translation Basic REST](https://cloud.google.com/translate/docs/reference/rest/v2/translate), [Lingva](https://github.com/thedaviddelta/lingva-translate), [MyMemory API](https://mymemory.translated.net/doc/spec.php), [LibreTranslate API](https://docs.libretranslate.com/api/).
- [Room](https://developer.android.com/training/data-storage/room), [DataStore](https://developer.android.com/topic/libraries/architecture/datastore), [Android Keystore](https://developer.android.com/privacy-and-security/keystore).

Dependencies are pinned in `app/build.gradle.kts` and SHA-256 verification metadata. The wrapper was generated by official Gradle8.10.2 and now boots the checksum-pinned Gradle8.13 distribution with AGP8.11.1/API36; it is build infrastructure rather than a legacy application binary. ML Kit/Tesseract supply independently resolved native libraries. The new JNI bridge builds the official llama.cpp source at commit `f3269ef96aee8c9ec8a3a89a14025e33641827e3` from a hash-pinned archive; its MIT notice is packaged in assets/licenses. [Native provenance and model fixtures](LOCAL_LLM.md). There are no legacy application modules, Git submodules, old AARs/APK libraries, or reused old JNI binaries in the new build.

Additional primary references: [AccessibilityService.takeScreenshot](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService#takeScreenshot(int,java.util.concurrent.Executor,android.accessibilityservice.AccessibilityService.TakeScreenshotCallback)), [Google Vision OCR](https://cloud.google.com/vision/docs/ocr), [Paging3](https://developer.android.com/topic/libraries/architecture/paging/v3-overview), [Android16 setup](https://developer.android.com/about/versions/16/setup-sdk). Official cloud translation/speech adapters and their exact contracts are documented beside their new implementations and in ANDROID_SPEECH.md; paid-account execution must be distinguished from local contract fixtures.

OCR traineddata downloads are pinned to an official `tessdata_fast` commit, byte size and SHA-256 in `ModelManager`. A temporary download replaces its destination only after verification. Other MT models are managed through the official ML Kit model manager.
