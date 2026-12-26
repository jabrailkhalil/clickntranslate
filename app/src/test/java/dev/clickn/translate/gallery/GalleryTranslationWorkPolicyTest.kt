// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.gallery

import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.OpenAiRequestOptions
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import java.io.IOException
import org.junit.Assert.assertEquals
import org.junit.Test

class GalleryTranslationWorkPolicyTest {
    @Test fun automaticRefinementsDiscloseAllEligibleRecipientsEvenForAnOfflineTranslator() {
        val policy = GalleryTranslationWorkPolicy
        val base = Settings(translatorEngine = TranslatorEngine.LOCAL_SAKURA, sourceLang = "ja", targetLang = "zh-CN",
            ocrEngine = OcrEngineKind.ML_KIT_AUTO, youdaoAppKey = "id", youdaoAppSecret = "secret",
            tencentSecretId = "id", tencentSecretKey = "secret", paddleAiStudioToken = "token",
            baiduOcrApiKey = "key", baiduOcrSecretKey = "secret", umiOcrBaseUrl = "https://umi.example",
            lunaOcrBaseUrl = "https://luna.example")
        for (engine in listOf(OcrEngineKind.YOUDAO, OcrEngineKind.TENCENT, OcrEngineKind.BAIDU,
                OcrEngineKind.PADDLE_AI_STUDIO, OcrEngineKind.UMI_OCR, OcrEngineKind.LUNA_OCR)) {
            val settings = base.copy(autoOcr = AutoOcrSettings(mapOf("en" to AutoOcrRoute(engine))))
            assertEquals(engine.name, setOf(engine), policy.ocrRecipients(settings))
            assertEquals(engine.name, true, policy.requiresNetwork(settings.ocrEngine, settings.translatorEngine,
                policy.automaticRoutes(settings)))
        }
        val mixed = base.copy(autoOcr = AutoOcrSettings(mapOf("ja" to AutoOcrRoute(OcrEngineKind.YOUDAO),
            "en" to AutoOcrRoute(OcrEngineKind.YOUDAO), "fr" to AutoOcrRoute(OcrEngineKind.LUNA_OCR))))
        assertEquals(listOf(OcrEngineKind.YOUDAO, OcrEngineKind.LUNA_OCR), policy.ocrRecipients(mixed).toList())
        val direct = mixed.copy(translatorEngine = TranslatorEngine.YOUDAO_PICTRANS)
        assertEquals(emptySet<OcrEngineKind>(), policy.ocrRecipients(direct))
        assertEquals(AutoOcrSettings(), policy.automaticRoutes(direct))
        assertEquals(true, policy.sendsImageToTranslator(direct))
        assertEquals(false, policy.sendsImageToOcr(mixed.copy(ocrEngine = OcrEngineKind.ML_KIT_JAPANESE)))
    }

    @Test fun unsupportedOrUnconfiguredAutomaticRoutesCannotActivateLater() {
        val selected = Settings(translatorEngine = TranslatorEngine.LOCAL_SAKURA, sourceLang = "ja", targetLang = "zh-CN",
            ocrEngine = OcrEngineKind.ML_KIT_AUTO, youdaoAppKey = "id", youdaoAppSecret = "secret",
            autoOcr = AutoOcrSettings(mapOf("ar" to AutoOcrRoute(OcrEngineKind.YOUDAO),
                "en" to AutoOcrRoute(OcrEngineKind.TENCENT), "ja" to AutoOcrRoute(OcrEngineKind.MANGA_OCR_JA))))
        val routes = GalleryTranslationWorkPolicy.automaticRoutes(selected)
        assertEquals(setOf("ja"), routes.routes.keys)
        assertEquals(false, GalleryTranslationWorkPolicy.sendsImageToOcr(selected))
        assertEquals(false, GalleryTranslationWorkPolicy.requiresNetwork(selected.ocrEngine, selected.translatorEngine, routes))
    }

    @Test fun unsupportedSakuraPairsNeverEnableNetworkTranslationOrImages() {
        val policy = GalleryTranslationWorkPolicy
        val ocr = OcrEngineKind.ML_KIT_AUTO
        val engine = TranslatorEngine.LOCAL_SAKURA
        for (capable in listOf(false, true)) {
            for ((source, target) in listOf("ja-JP" to "zh-CN", "ja" to "en", "en" to "zh-CN")) {
                val route = policy.resolvedTranslator(engine, source, target, capable)
                assertEquals(engine, route)
                assertEquals(false, policy.requiresNetwork(ocr, route))
                assertEquals(true, policy.requiresNetwork(OcrEngineKind.TENCENT, route))
                val settings = Settings(translatorEngine = engine, sourceLang = source, targetLang = target,
                    ocrEngine = ocr, openAiRequestOptions = OpenAiRequestOptions(sendScreenImage = true))
                assertEquals(false, policy.sendsImageToTranslator(settings))
                assertEquals(false, policy.sendsImageToOcr(settings))
            }
        }
    }

    @Test fun imageRecipientsMatchTheActualOcrAndTranslationRoutes() {
        val remoteOcr = setOf(OcrEngineKind.TENCENT, OcrEngineKind.YOUDAO, OcrEngineKind.BAIDU,
            OcrEngineKind.PADDLE_AI_STUDIO, OcrEngineKind.UMI_OCR, OcrEngineKind.LUNA_OCR)
        val imageTranslators = setOf(TranslatorEngine.OPENAI, TranslatorEngine.ANTHROPIC)
        for (engine in TranslatorEngine.entries) for (ocr in OcrEngineKind.entries) {
            for (enabled in listOf(false, true)) {
                val selection = Settings(ocrEngine = ocr, translatorEngine = engine,
                    openAiRequestOptions = OpenAiRequestOptions(sendScreenImage = enabled))
                val description = "$engine / $ocr / share image $enabled"
                val direct = engine == TranslatorEngine.YOUDAO_PICTRANS
                assertEquals(description, !direct && ocr in remoteOcr,
                    GalleryTranslationWorkPolicy.sendsImageToOcr(selection))
                assertEquals(description, direct || (enabled && engine in imageTranslators),
                    GalleryTranslationWorkPolicy.sendsImageToTranslator(selection))
            }
        }
    }

    @Test fun redeliveredWorkersIgnoreAllTerminalTaskStates() {
        val runnable = setOf(GalleryTaskStatus.QUEUED, GalleryTaskStatus.RUNNING, GalleryTaskStatus.WAITING_RETRY)
        for (status in GalleryTaskStatus.entries) assertEquals(status.name, status in runnable, canProcessGalleryTask(status))
    }


    @Test
    fun `selection normalization is table driven`() {
        data class Case(
            val name: String,
            val input: List<String>,
            val expected: List<String>,
        )

        listOf(
            Case("empty selection", emptyList(), emptyList()),
            Case("blank values removed", listOf("", "  ", "content://a"), listOf("content://a")),
            Case(
                "duplicates keep first order",
                listOf("content://a", "content://b", "content://a"),
                listOf("content://a", "content://b"),
            ),
            Case("values are trimmed", listOf(" content://a "), listOf("content://a")),
            Case(
                "selection is capped",
                (0..GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK).map { "content://$it" },
                (0 until GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK).map { "content://$it" },
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.normalizeSelection(case.input),
            )
        }
    }

    @Test
    fun `selection editing is table driven`() {
        data class Case(
            val name: String,
            val current: List<String>,
            val additions: List<String> = emptyList(),
            val removal: String? = null,
            val expected: List<String>,
        )

        listOf(
            Case(
                name = "new images append in picker order",
                current = listOf("content://a"),
                additions = listOf("content://b", "content://c"),
                expected = listOf("content://a", "content://b", "content://c"),
            ),
            Case(
                name = "adding an existing image does not duplicate it",
                current = listOf("content://a", "content://b"),
                additions = listOf("content://b", "content://c"),
                expected = listOf("content://a", "content://b", "content://c"),
            ),
            Case(
                name = "blank additions are ignored",
                current = listOf("content://a"),
                additions = listOf("", "  "),
                expected = listOf("content://a"),
            ),
            Case(
                name = "adding stops at task limit",
                current = (0 until GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK)
                    .map { "content://$it" },
                additions = listOf("content://overflow"),
                expected = (0 until GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK)
                    .map { "content://$it" },
            ),
            Case(
                name = "selected image can be removed",
                current = listOf("content://a", "content://b", "content://c"),
                removal = "content://b",
                expected = listOf("content://a", "content://c"),
            ),
            Case(
                name = "removing an unknown image keeps selection",
                current = listOf("content://a"),
                removal = "content://missing",
                expected = listOf("content://a"),
            ),
            Case(
                name = "last selected image can be removed",
                current = listOf("content://a"),
                removal = "content://a",
                expected = emptyList(),
            ),
        ).forEach { case ->
            val actual = case.removal?.let {
                GalleryTranslationWorkPolicy.removeSelection(case.current, it)
            } ?: GalleryTranslationWorkPolicy.mergeSelection(case.current, case.additions)
            assertEquals(case.name, case.expected, actual)
        }
    }

    @Test
    fun `shared image selection is table driven`() {
        data class Case(
            val name: String,
            val action: String?,
            val mimeType: String?,
            val singleUri: String? = null,
            val multipleUris: List<String> = emptyList(),
            val expected: List<String>,
        )

        listOf(
            Case(
                name = "single shared image",
                action = GalleryTranslationWorkPolicy.ACTION_SEND,
                mimeType = "image/png",
                singleUri = "content://screenshot",
                expected = listOf("content://screenshot"),
            ),
            Case(
                name = "multiple shared images keep order and remove duplicates",
                action = GalleryTranslationWorkPolicy.ACTION_SEND_MULTIPLE,
                mimeType = "image/jpeg",
                multipleUris = listOf("content://a", "content://b", "content://a"),
                expected = listOf("content://a", "content://b"),
            ),
            Case(
                name = "wildcard image mime is accepted",
                action = GalleryTranslationWorkPolicy.ACTION_SEND,
                mimeType = "image/*",
                singleUri = "content://image",
                expected = listOf("content://image"),
            ),
            Case(
                name = "non image share is rejected",
                action = GalleryTranslationWorkPolicy.ACTION_SEND,
                mimeType = "text/plain",
                singleUri = "content://text",
                expected = emptyList(),
            ),
            Case(
                name = "unsupported action is rejected",
                action = "android.intent.action.VIEW",
                mimeType = "image/png",
                singleUri = "content://image",
                expected = emptyList(),
            ),
            Case(
                name = "single share without stream is empty",
                action = GalleryTranslationWorkPolicy.ACTION_SEND,
                mimeType = "image/png",
                expected = emptyList(),
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.sharedImageSelection(
                    action = case.action,
                    mimeType = case.mimeType,
                    singleUri = case.singleUri,
                    multipleUris = case.multipleUris,
                ),
            )
        }
    }

    @Test
    fun `network constraints are table driven across engine combinations`() {
        data class Case(
            val name: String,
            val ocr: OcrEngineKind,
            val translator: TranslatorEngine,
            val expected: Boolean,
        )

        listOf(
            Case(
                "fully local ML Kit",
                OcrEngineKind.ML_KIT_AUTO,
                TranslatorEngine.GOOGLE_ML_KIT,
                false,
            ),
            Case(
                "local Paddle and local LLM",
                OcrEngineKind.PADDLE_ONNX,
                TranslatorEngine.LOCAL_HY_MT2,
                false,
            ),
            Case(
                "cloud OCR with local translation",
                OcrEngineKind.BAIDU,
                TranslatorEngine.GOOGLE_ML_KIT,
                true,
            ),
            Case(
                "local OCR with cloud translation",
                OcrEngineKind.MANGA_OCR_JA,
                TranslatorEngine.BAIDU_FANYI,
                true,
            ),
            Case(
                "LAN OCR still needs connectivity",
                OcrEngineKind.UMI_OCR,
                TranslatorEngine.LOCAL_HY_MT2,
                true,
            ),
            Case(
                "end to end picture translation",
                OcrEngineKind.ML_KIT_AUTO,
                TranslatorEngine.YOUDAO_PICTRANS,
                true,
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.requiresNetwork(case.ocr, case.translator),
            )
        }
    }

    @Test
    fun `terminal task state is table driven`() {
        data class Case(
            val name: String,
            val progress: GalleryTaskProgress,
            val canceled: Boolean = false,
            val expected: GalleryTaskStatus,
        )

        listOf(
            Case("empty task", GalleryTaskProgress(0, 0, 0), expected = GalleryTaskStatus.FAILED),
            Case("still running", GalleryTaskProgress(5, 2, 1), expected = GalleryTaskStatus.RUNNING),
            Case("all succeeded", GalleryTaskProgress(5, 5, 0), expected = GalleryTaskStatus.SUCCEEDED),
            Case("all failed", GalleryTaskProgress(5, 0, 5), expected = GalleryTaskStatus.FAILED),
            Case("partial success", GalleryTaskProgress(5, 3, 2), expected = GalleryTaskStatus.PARTIAL),
            Case("retry excludes canceled remainder", GalleryTaskProgress(5, 3, 0, 2), expected = GalleryTaskStatus.PARTIAL),
            Case("retry failed with canceled remainder", GalleryTaskProgress(5, 0, 3, 2), expected = GalleryTaskStatus.FAILED),
            Case("retry still has pending work", GalleryTaskProgress(5, 1, 1, 2), expected = GalleryTaskStatus.RUNNING),
            Case(
                "cancel overrides progress",
                GalleryTaskProgress(5, 3, 2),
                canceled = true,
                expected = GalleryTaskStatus.CANCELED,
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.terminalStatus(case.progress, case.canceled),
            )
        }
    }

    @Test
    fun `retry classification is table driven`() {
        data class Case(
            val name: String,
            val error: Throwable,
            val attempt: Int,
            val expected: Boolean,
        )

        listOf(
            Case("IO exception", IOException("offline"), 0, true),
            Case("wrapped IO exception", IllegalStateException("request", IOException("reset")), 1, true),
            Case("rate limited", IllegalStateException("HTTP 429"), 0, true),
            Case("server unavailable", IllegalStateException("HTTP 503"), 2, true),
            Case("authentication failure", IllegalStateException("HTTP 401"), 0, false),
            Case("invalid configuration", IllegalArgumentException("missing key"), 0, false),
            Case("retry budget exhausted", IOException("offline"), 3, false),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.shouldRetry(case.error, case.attempt),
            )
        }
    }

    @Test
    fun `foreground policy covers long and local model work`() {
        data class Case(
            val name: String,
            val count: Int,
            val translator: TranslatorEngine,
            val expected: Boolean,
        )

        listOf(
            Case("small cloud batch", 3, TranslatorEngine.BAIDU_FANYI, false),
            Case("large cloud batch", 10, TranslatorEngine.BAIDU_FANYI, true),
            Case("single Sakura image", 1, TranslatorEngine.LOCAL_SAKURA, true),
            Case("single HyMT2 image", 1, TranslatorEngine.LOCAL_HY_MT2, true),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                GalleryTranslationWorkPolicy.shouldUseForeground(case.count, case.translator),
            )
        }
    }

    @Test
    fun `failed translation retry follows setting and retry budget`() {
        data class Case(
            val name: String,
            val enabled: Boolean,
            val attempt: Int,
            val expected: Boolean,
        )

        listOf(
            Case("disabled", false, 0, false),
            Case("first retry", true, 1, true),
            Case("second retry is blocked", true, 2, false),
            Case("budget exhausted", true, 3, false),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
            GalleryTranslationWorkPolicy.shouldRetryFailedTranslation(
                    case.enabled,
                    case.attempt,
                ),
            )
        }
    }
}
