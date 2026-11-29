// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import android.app.ActivityManager
import android.graphics.Bitmap
import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrRoutingPolicy
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.download.ModelReadinessChecker
import dev.clickn.translate.translate.PageTranslationGroupingPolicy
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import timber.log.Timber

internal data class AutomaticOcrResult(val blocks: List<TextBlock>, val manga: Boolean = false)

/** A capture-local bounded memo, including negative guesses. Passing Arabic from its own recognizer bypasses ML Kit. */
internal class FrameLanguageGuesses(private val detect: suspend (String) -> String?) {
    private val seen = HashMap<String, String?>()
    suspend fun forText(text: String, reported: String?): String? {
        if (reported == "ar") return "ar"
        val key = text.take(1000)
        if (seen.containsKey(key)) return seen[key]
        if (seen.size == 128) return null
        return detect(key).also { seen[key] = it }
    }
}

private class FrameLabels(val settings: Settings, identify: suspend (String) -> String?) {
    val wholePage = PageTranslationGroupingPolicy.shouldMergeAll(
        settings.renderMode, settings.mergeAdjacentBlocks, settings.mergeStrength)
    private val guesses = FrameLanguageGuesses(identify)
    private var firstFreeParent = 0

    private suspend fun withLanguages(blocks: List<TextBlock>): List<TextBlock> = blocks.map { block ->
        val lang = guesses.forText(block.text, block.recognizedLanguage)
        if (block.recognizedLanguage == lang) block else block.copy(recognizedLanguage = lang)
    }

    suspend fun fromPass(raw: List<TextBlock>): List<TextBlock> {
        val tagged = withLanguages(raw)
        if (wholePage) {
            // A group number is local to its engine call, including any later refinement call.
            val localParents = mutableMapOf<Int, Int>()
            return tagged.map { block ->
                val parent = block.parentRegionId
                if (parent == null) block else block.copy(parentRegionId = localParents.getOrPut(parent) { firstFreeParent++ })
            }
        }
        if (settings.mergeAdjacentBlocks) return tagged
        val paragraphs = prepareAutomaticEnglishParagraphBlocks(tagged)
        return if (paragraphs == tagged) tagged else withLanguages(paragraphs)
    }
}

@Singleton
class AutomaticOcrRecognizer @Inject constructor(
    private val mlKit: MlKitOcrEngine,
    private val identifier: OcrTextLanguageIdentifier,
    private val readiness: ModelReadinessChecker,
    private val tesseractModels: TesseractModelStore,
    @ApplicationContext private val context: Context,
) {
    private val parallelism = Semaphore(if (context.getSystemService(ActivityManager::class.java)?.isLowRamDevice == true) 1 else 2)

    internal suspend fun recognize(
        bitmap: Bitmap, settings: Settings, recognize: suspend (Bitmap, OcrEngineKind, Settings) -> List<TextBlock>,
    ): AutomaticOcrResult {
        val labels = FrameLabels(settings, identifier::identify)
        val arabic = AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V5_ARABIC)
        val installed = mutableMapOf<AutoOcrRoute, Boolean>()
        fun installedRoute(route: AutoOcrRoute): Boolean = installed.getOrPut(route) {
            when (route.engine) {
                OcrEngineKind.PADDLE_ONNX -> readiness.paddle(route.paddleVersion).ready
                OcrEngineKind.MANGA_OCR_JA -> readiness.mangaOcr().ready
                OcrEngineKind.TESSERACT_ARABIC -> tesseractModels.state.value.ready
                else -> true
            }
        }
        tesseractModels.refresh()
        val tess = tesseractModels.state.value.ready
        val paddle = withContext(Dispatchers.IO) { installedRoute(arabic) }
        if (!paddle && !tess && requiresArabicOcrBootstrap(settings))
            throw ModelNotReadyException(context.getString(R.string.settings_tesseract_models_missing))

        val order = autoOcrBootstrapEngines(tess, paddle)
        val passes = coroutineScope {
            // Only the on-device script recognizers overlap. The optional Arabic recognizer follows them.
            val deferred = order.map { engine ->
                when (engine) {
                    OcrEngineKind.TESSERACT_ARABIC, OcrEngineKind.PADDLE_ONNX -> null
                    else -> async { parallelism.withPermit { mlKit.recognize(bitmap, engine, settings) } }
                }
            }
            val result = LinkedHashMap<OcrEngineKind, List<TextBlock>>()
            for ((i, engine) in order.withIndex()) {
                val samples = deferred[i]?.await() ?: try {
                    val version = if (engine == OcrEngineKind.PADDLE_ONNX) arabic.paddleVersion else settings.paddleModelVersion
                    recognize(bitmap, engine, settings.copy(sourceLang = "auto", paddleModelVersion = version))
                } catch (unavailable: ModelNotReadyException) {
                    if (requiresArabicOcrBootstrap(settings)) throw unavailable
                    continue
                }
                val marked = labels.fromPass(samples)
                result[engine] = marked
                if (settings.developerOptionsEnabled) Timber.tag("AutoOCR").d(
                    "candidate=%s blocks=%d score=%.3f languages=%s", engine, marked.size,
                    AutoOcrLanguagePolicy.score(marked.map(::evidence)), marked.map { it.recognizedLanguage }.distinct())
            }
            result
        }
        val preliminary = unique(passes.values.flatten())
        if (preliminary.isEmpty()) return AutomaticOcrResult(emptyList())
        val weights = LinkedHashMap<String, Long>()
        for (block in preliminary) {
            val lang = block.recognizedLanguage ?: continue
            weights[lang] = weights.getOrDefault(lang, 0L) + block.text.length
        }
        var output = preliminary
        var manga = false
        for (entry in weights.entries.sortedByDescending { it.value }.take(4)) {
            val language = entry.key
            val route = withContext(Dispatchers.IO) { AutoOcrRoutingPolicy.resolve(settings, language, ::installedRoute) } ?: continue
            val reuse = route.engine != OcrEngineKind.PADDLE_ONNX || route == arabic
            val existing = if (reuse) passes[route.engine] else null
            val candidates = try {
                existing ?: labels.fromPass(recognize(bitmap, route.engine, AutoOcrRoutingPolicy.settingsFor(settings, language, route)))
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (error: Exception) {
                Timber.tag("AutoOCR").w(error, "Refinement failed language=%s engine=%s", language, route.engine)
                continue
            }
            val selected = unique(candidates)
            val valid = completeAutoOcrRefinements(output, selected, language, ::evidence, ::overlaps) { old, new ->
                coversAutoOcrSourceRects(footprint(old), new.flatMap(::footprint))
            }
            val replaced = replaceAutoOcrRegions(output, valid, language, { it.recognizedLanguage }, ::overlaps)
            if (replaced != output) {
                manga = manga || route.engine == OcrEngineKind.MANGA_OCR_JA
                output = replaced
            }
        }
        val sorted = output.sortedWith(compareBy({ it.boundingBox.top }, { it.boundingBox.left }))
        return AutomaticOcrResult(if (labels.wholePage) sorted else sorted.map {
            if (it.parentRegionId == null) it else it.copy(parentRegionId = null)
        }, manga)
    }

    private fun unique(blocks: List<TextBlock>) = selectAutoOcrRegions(blocks, ::evidence, ::overlaps)
    private fun evidence(block: TextBlock) = AutoOcrEvidence(block.text, block.recognizedLanguage, block.confidence)
    private fun footprint(block: TextBlock) = block.sourceBoxes.ifEmpty { listOf(block.boundingBox) }
        .map { MergeDebugRect(it.left, it.top, it.right, it.bottom) }
    private fun overlaps(left: TextBlock, right: TextBlock) =
        automaticRegionsOverlap(left.boundingBox, right.boundingBox, { it.left }, { it.top }, { it.right }, { it.bottom })
}

internal inline fun <T> automaticRegionsOverlap(a: T, b: T, left: (T) -> Int, top: (T) -> Int,
                                                right: (T) -> Int, bottom: (T) -> Int): Boolean {
    val w1 = right(a).toLong() - left(a)
    val h1 = bottom(a).toLong() - top(a)
    val w2 = right(b).toLong() - left(b)
    val h2 = bottom(b).toLong() - top(b)
    if (minOf(w1,h1,w2,h2) <= 0L) return false
    val width = minOf(right(a), right(b)).toLong() - maxOf(left(a),left(b))
    val height = minOf(bottom(a),bottom(b)).toLong() - maxOf(top(a),top(b))
    if (width <= 0L || height <= 0L) return false
    return width * height.toDouble() >= .5 * minOf(w1 * h1.toDouble(), w2 * h2.toDouble())
}
