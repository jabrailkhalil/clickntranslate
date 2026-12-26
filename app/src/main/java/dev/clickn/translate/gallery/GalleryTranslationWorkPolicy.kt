package dev.clickn.translate.gallery

import android.content.Intent
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.llm.LocalLlmDeviceCapability
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.TranslationVisualContextPolicy
import java.io.IOException
import java.net.URI
import java.net.URISyntaxException
import java.util.Collections
import java.util.IdentityHashMap

internal object GalleryTranslationWorkPolicy {
    const val ACTION_SEND = Intent.ACTION_SEND
    const val ACTION_SEND_MULTIPLE = Intent.ACTION_SEND_MULTIPLE
    const val MAX_IMAGES_PER_TASK = 100
    const val MAX_RETRY_ATTEMPTS = 3
    const val FOREGROUND_IMAGE_THRESHOLD = 10
    const val WORK_TAG = "gallery_translation"

    fun uniqueWorkName(taskId: String) = "${WORK_TAG}_$taskId"

    private fun selection(values: Sequence<String>, keep: (String) -> Boolean = { true }): List<String> {
        val result = LinkedHashSet<String>()
        for (raw in values) {
            val entry = raw.trim()
            if (entry.isNotEmpty() && keep(entry)) result.add(entry)
            if (result.size == MAX_IMAGES_PER_TASK) break
        }
        return result.toList()
    }

    fun normalizeSelection(uriStrings: List<String>): List<String> = selection(uriStrings.asSequence())

    fun mergeSelection(current: List<String>, additions: List<String>): List<String> =
        selection(current.asSequence() + additions.asSequence())

    fun removeSelection(current: List<String>, uriString: String): List<String> {
        val target = uriString.trim()
        return normalizeSelection(current).filterNot(target::equals)
    }

    fun sharedImageSelection(action: String?, mimeType: String?, singleUri: String?, multipleUris: List<String>): List<String> {
        if (mimeType?.startsWith("image/", ignoreCase = true) != true) return emptyList()
        val entries = when (action) {
            ACTION_SEND -> sequenceOf(singleUri ?: return emptyList())
            ACTION_SEND_MULTIPLE -> multipleUris.asSequence()
            else -> return emptyList()
        }
        return selection(entries) { value ->
            try {
                val uri = URI(value)
                uri.scheme.equals("content", true) && !uri.rawAuthority.isNullOrBlank() && uri.rawUserInfo == null
            } catch (invalid: URISyntaxException) {
                false
            }
        }
    }

    private val remoteTranslators = setOf(
        TranslatorEngine.GOOGLE, TranslatorEngine.MYMEMORY, TranslatorEngine.LINGVA, TranslatorEngine.LIBRETRANSLATE,
        TranslatorEngine.OPENAI, TranslatorEngine.ANTHROPIC, TranslatorEngine.DEEPL, TranslatorEngine.YOUDAO_PICTRANS,
        TranslatorEngine.TENCENT, TranslatorEngine.BAIDU_FANYI, TranslatorEngine.VOLC, TranslatorEngine.NIUTRANS,
    )
    private val networkOcr = setOf(OcrEngineKind.TENCENT, OcrEngineKind.YOUDAO, OcrEngineKind.BAIDU,
        OcrEngineKind.PADDLE_AI_STUDIO, OcrEngineKind.LUNA_OCR, OcrEngineKind.UMI_OCR)

    fun requiresNetwork(ocrEngine: OcrEngineKind, translatorEngine: TranslatorEngine) =
        ocrEngine in networkOcr || translatorEngine in remoteTranslators

    fun resolvedTranslator(
        engine: TranslatorEngine, source: String, target: String,
        deviceCapable: Boolean = LocalLlmDeviceCapability.supportsNativeInference(),
    ): TranslatorEngine = RoutingTranslator.routedEngine(engine, source, target, deviceCapable) ?: engine

    // PicTrans reads the image directly and bypasses the selected OCR engine.
    // Other network translators receive only text unless visual context is enabled.
    fun sendsImageToOcr(settings: Settings): Boolean =
        settings.translatorEngine != TranslatorEngine.YOUDAO_PICTRANS && settings.ocrEngine in networkOcr

    fun sendsImageToTranslator(settings: Settings): Boolean =
        settings.translatorEngine == TranslatorEngine.YOUDAO_PICTRANS || TranslationVisualContextPolicy.shouldPrepare(settings)

    fun shouldUseForeground(imageCount: Int, translatorEngine: TranslatorEngine): Boolean =
        imageCount >= FOREGROUND_IMAGE_THRESHOLD || translatorEngine == TranslatorEngine.LOCAL_HY_MT2 ||
            translatorEngine == TranslatorEngine.LOCAL_SAKURA

    fun terminalStatus(progress: GalleryTaskProgress, canceled: Boolean): GalleryTaskStatus {
        if (canceled) return GalleryTaskStatus.CANCELED
        if (progress.total < 1) return GalleryTaskStatus.FAILED
        if (progress.completed.toLong() + progress.canceled < progress.total) return GalleryTaskStatus.RUNNING
        if (progress.succeeded == progress.total) return GalleryTaskStatus.SUCCEEDED
        return if (progress.succeeded == 0 && progress.partial == 0) GalleryTaskStatus.FAILED else GalleryTaskStatus.PARTIAL
    }

    private val transientFailure = Regex(
        "time(?:d |)out|http (?:408|425|429|500|502|503|504)|too many requests|temporarily unavailable|connection (?:reset|refused)",
        RegexOption.IGNORE_CASE,
    )

    fun shouldRetry(error: Throwable, attemptCount: Int): Boolean {
        if (attemptCount >= MAX_RETRY_ATTEMPTS) return false
        var next: Throwable? = error
        val inspected = Collections.newSetFromMap(IdentityHashMap<Throwable, Boolean>())
        while (next != null && inspected.size < 32 && inspected.add(next)) {
            if (next is IOException || next.message?.let(transientFailure::containsMatchIn) == true) return true
            next = next.cause
        }
        return false
    }

    fun shouldRetryFailedTranslation(enabled: Boolean, attemptCount: Int) = enabled && attemptCount == 1
}
