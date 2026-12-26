// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Rect
import android.os.SystemClock
import dev.clickn.translate.R
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleDetectionProfile
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.adaptiveOverlayActive
import dev.clickn.translate.util.CpuThreadPolicy
import dev.clickn.translate.util.ReusableDirectBufferPool
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber
import java.nio.FloatBuffer
import kotlinx.coroutines.CompletableDeferred
import java.util.Locale
import java.util.concurrent.atomic.AtomicLong

internal enum class PaddleCropOrientation {
    ORIGINAL,
    ROTATED_90,
}

internal data class PaddleSessionReadinessDecision(
    val invalidateLoadedSessions: Boolean,
    val reuseLoadedSessions: Boolean,
)

internal fun paddleSessionReadinessDecision(requestedVersion: PaddleModelVersion, loadedVersion: PaddleModelVersion?,
                                           detSessionReady: Boolean, recSessionReady: Boolean): PaddleSessionReadinessDecision {
    val same = loadedVersion == requestedVersion
    return PaddleSessionReadinessDecision(!same, same && detSessionReady && recSessionReady)
}

internal data class PaddleRecognitionResizePlan(val naturalWidth: Int, val targetWidth: Int, val capped: Boolean)

internal object PaddleRecognitionSizing {
    const val TARGET_HEIGHT = 48
    const val MIN_WIDTH = 8
    const val OFFICIAL_BASE_WIDTH = 320
    const val MAX_DYNAMIC_WIDTH = 3200

    fun plan(cropWidth: Int, cropHeight: Int): PaddleRecognitionResizePlan {
        require(minOf(cropWidth, cropHeight) > 0) { "Empty recognition crop" }
        val span = (cropWidth.toLong() * TARGET_HEIGHT + cropHeight - 1) / cropHeight
        val natural = span.coerceIn(MIN_WIDTH.toLong(), Int.MAX_VALUE.toLong()).toInt()
        return PaddleRecognitionResizePlan(natural, minOf(natural, MAX_DYNAMIC_WIDTH), natural > MAX_DYNAMIC_WIDTH)
    }

    fun tensorWidth(modelVersion: PaddleModelVersion?, contentWidth: Int): Int {
        require(contentWidth in MIN_WIDTH..MAX_DYNAMIC_WIDTH) { "Invalid recognition input width" }
        return when (modelVersion) {
            PaddleModelVersion.V5_ARABIC, PaddleModelVersion.V5_KOREAN -> maxOf(OFFICIAL_BASE_WIDTH, contentWidth)
            else -> contentWidth
        }
    }

    fun arabicWordProbeWidth(contentWidth: Int): Int = minOf(tensorWidth(PaddleModelVersion.V5_ARABIC, contentWidth),
        maxOf(128, ((contentWidth + 31) / 32 + 1) * 32))
}

internal fun paddleVerticalCropRotationDegrees(width: Int, height: Int): Float? =
    if (height * 2L > width * 3L) -90f else null

internal data class PaddleRecognitionCandidate(
    val text: String,
    val score: Float,
    val orientation: PaddleCropOrientation,
    val targetWidth: Int = 0,
    val naturalWidth: Int = targetWidth,
    val widthCapped: Boolean = false,
    val ctcSteps: Int = 0,
    val numClasses: Int = 0,
    val nonBlankSteps: Int = 0,
    val outOfRangeIdx: Int = 0,
    val emittedChars: Int = text.count { !it.isWhitespace() },
    val elapsedMs: Long = 0L,
    val tensorWidth: Int = targetWidth,
    val ctcTokens: List<PaddleCtcToken> = emptyList(),
    val attachedMark: ArabicWordMarks.DetachedMark? = null,
)

internal data class PaddleRecognizedText(
    val text: String,
    val confidence: Float,
)

internal data class PaddleMangaLineRecognition(
    val memberIndex: Int,
    val text: String,
    val confidence: Float,
    val modelVersion: String,
)

internal fun paddleRecognizedText(candidate: PaddleRecognitionCandidate?): PaddleRecognizedText =
    PaddleRecognizedText(candidate?.text.orEmpty(), normalizedPaddleScore(candidate?.score ?: 0f))

private fun normalizedPaddleScore(score: Float) = if (score.isFinite()) score.coerceIn(0f, 1f) else 0f

internal data class PaddleProbMapStats(val width: Int, val height: Int, val min: Float, val max: Float, val mean: Float,
                                      val aboveBinThresh: Int, val aboveScoreThresh: Int) {
    val pixels: Int get() = width * height
    val aboveBinRatio: Float get() = if (pixels > 0) aboveBinThresh.toFloat() / pixels else 0f
    val aboveScoreRatio: Float get() = if (pixels > 0) aboveScoreThresh.toFloat() / pixels else 0f
    fun toLogString(): String = "probMap=%dx%d min=%.3f max=%.3f mean=%.3f aboveBin=%d/%.3f aboveScore=%d/%.3f"
        .format(Locale.US, width, height, min, max, mean, aboveBinThresh, aboveBinRatio, aboveScoreThresh, aboveScoreRatio)
}

internal data class PaddleLogTextStats(val length: Int, val nonWhitespace: Int, val cjk: Int, val ascii: Int,
                                      val punctuation: Int, val whitespace: Int, val sample: String) {
    fun toLogString() = "len=$length nonWs=$nonWhitespace cjk=$cjk ascii=$ascii punct=$punctuation ws=$whitespace sample=\"$sample\""
}

internal fun paddleProbMapStats(probMap: Array<FloatArray>, binThresh: Float, scoreThresh: Float): PaddleProbMapStats {
    var sum = 0.0
    var low = Float.POSITIVE_INFINITY
    var high = Float.NEGATIVE_INFINITY
    var binary = 0
    var scored = 0
    var size = 0
    for (line in probMap) for (p in line) {
        if (!p.isFinite()) continue
        sum += p
        low = minOf(low, p)
        high = maxOf(high, p)
        size++
        if (p >= binThresh) binary++
        if (p >= scoreThresh) scored++
    }
    return PaddleProbMapStats(probMap.firstOrNull()?.size ?: 0, probMap.size, if (size == 0) 0f else low,
        if (size == 0) 0f else high, if (size == 0) 0f else (sum / size).toFloat(), binary, scored)
}

private val paddlePunctuationTypes = setOf(CharCategory.CONNECTOR_PUNCTUATION, CharCategory.DASH_PUNCTUATION,
    CharCategory.START_PUNCTUATION, CharCategory.END_PUNCTUATION, CharCategory.INITIAL_QUOTE_PUNCTUATION,
    CharCategory.FINAL_QUOTE_PUNCTUATION, CharCategory.OTHER_PUNCTUATION)

internal fun paddleLogTextStats(text: String, maxSampleChars: Int = 160): PaddleLogTextStats {
    var spaces = 0
    var asian = 0
    var ascii = 0
    var punctuation = 0
    for (c in text) {
        when {
            c.isWhitespace() -> spaces++
            c in '!'..'~' -> ascii++
            c.code in 0x3400..0x4DBF || c.code in 0x4E00..0x9FFF || c.code in 0xF900..0xFAFF ||
                c.code in 0x3040..0x30FF || c.code in 0xAC00..0xD7AF -> asian++
        }
        if (c.category in paddlePunctuationTypes) punctuation++
    }
    return PaddleLogTextStats(text.length, text.length - spaces, asian, ascii, punctuation, spaces, text.forPaddleOcrLog(maxSampleChars))
}

internal fun parsePaddleYamlCharacterDict(lines: List<String>): List<String> = readPaddleDictionary(lines.asSequence())

/** Reads the model's scalar-list vocabulary in order. Ordinary spaces wrap the YAML syntax;
 * an IDEOGRAPHIC SPACE or an escaped whitespace entry is itself a dictionary symbol. */
private fun readPaddleDictionary(lines: Sequence<String>): List<String> {
    val entries = ArrayList<String>()
    var found = false
    for (line in lines) {
        val value = line.trimStart(' ', '\t').trimEnd('\r', '\n')
        if (!found) {
            found = value == "character_dict:"
            continue
        }
        if (value.isBlank() || value.startsWith('#')) continue
        if (value.length < 2 || value[0] != '-' || (value[1] != ' ' && value[1] != '\t')) break
        val scalar = value.substring(2).trim(' ', '\t')
        if (scalar.isEmpty()) continue
        val quote = scalar.first()
        val quoted = scalar.length >= 2 && (quote == '\'' || quote == '"') && scalar.last() == quote
        val body = if (quoted) scalar.substring(1, scalar.lastIndex) else scalar
        entries.add(buildString {
            var i = 0
            while (i < body.length) {
                val c = body[i++]
                if (c == '\'' && quoted && quote == '\'' && i < body.length && body[i] == '\'') {
                    append(c)
                    i++
                } else if (c == '\\' && i < body.length) {
                    when (body[i]) {
                        'n' -> { append('\n'); i++ }
                        't' -> { append('\t'); i++ }
                        '\\', '\'', '"' -> append(body[i++])
                        else -> append(c)
                    }
                } else append(c)
            }
        })
    }
    return entries
}

internal fun String.forPaddleOcrLog(maxChars: Int = 160): String {
    val limit = maxOf(0, maxChars)
    val sample = StringBuilder()
    for (letter in this) {
        if (sample.length == limit) return sample.append("...").toString()
        if (letter == '\n' || letter == '\r') {
            sample.append('\\')
            if (sample.length == limit) return sample.append("...").toString()
        }
        sample.append(when (letter) { '\n' -> 'n'; '\r' -> 'r'; else -> letter })
    }
    return sample.toString()
}

internal fun choosePaddleRecognitionCandidate(candidates: List<PaddleRecognitionCandidate>): PaddleRecognitionCandidate? {
    var best: PaddleRecognitionCandidate? = null
    var quality = Float.NEGATIVE_INFINITY
    var width = -1
    for (candidate in candidates) {
        val q = paddleRecognitionQuality(candidate)
        val n = candidate.text.count { !it.isWhitespace() }
        val old = best
        val confidence = candidate.score.takeIf(Float::isFinite) ?: 0f
        val oldConfidence = old?.score?.takeIf(Float::isFinite) ?: 0f
        val preferred = when {
            old == null -> true
            q != quality -> q > quality
            n != width -> n > width
            confidence != oldConfidence -> confidence > oldConfidence
            else -> candidate.orientation == PaddleCropOrientation.ORIGINAL && old.orientation != PaddleCropOrientation.ORIGINAL
        }
        if (preferred) {
            best = candidate
            quality = q
            width = n
        }
    }
    return best
}

internal fun paddleRecognitionQuality(candidate: PaddleRecognitionCandidate): Float {
    var count = 0
    var useful = 0
    for (letter in candidate.text) {
        if (letter.isWhitespace()) continue
        count++
        if (letter.isLetterOrDigit()) useful++
    }
    return if (count == 0) -1f else normalizedPaddleScore(candidate.score) + minOf(count, 20) * .06f + useful.toFloat() / count * .15f
}

@Singleton
class PaddleOcrEngine @Inject constructor(
    @ApplicationContext private val context: Context,
    private val modelInstaller: PaddleModelInstaller,
    private val settingsRepository: dev.clickn.translate.data.SettingsRepository,
    private val logRepository: dev.clickn.translate.data.LogRepository,
    private val shapeAwareSessionStore: ShapeAwareBubbleSessionStore,
) : OcrEngine {

    private data class PreparedRecognitionCrop(
        val boxIndex: Int,
        val crop: Bitmap,
        val orientation: PaddleCropOrientation,
        val resizePlan: PaddleRecognitionResizePlan,
    )

    private val modelUse = PaddleModelUse<PaddleModelVersion>(::releaseSessions)
    private class Loaded(val version: PaddleModelVersion, val environment: OrtEnvironment, val detector: OrtSession,
                         val recognizer: OrtSession, val alphabet: List<String>) {
        val fathatan = if (version == PaddleModelVersion.V5_ARABIC) alphabet.indexOf(ArabicFathatanEvidence.FATHATAN) + 1 else 0
    }
    @Volatile private var active: Loaded? = null
    private val env get() = active?.environment
    private val loadedVersion get() = active?.version
    private val keys get() = active?.alphabet.orEmpty()
    private val recSession get() = active?.recognizer
    private val detSession get() = active?.detector
    private val fathatanClass get() = active?.fathatan ?: 0
    private val runCounter = AtomicLong(0L)
    private val detectCallCounter = AtomicLong(0L)
    private val detInputBufferPool = ReusableDirectBufferPool(
        maxRetainedFloatBuffers = 2,
        maxRetainedLongBuffers = 0,
    )
    private val ortThreads by lazy { CpuThreadPolicy.select(CpuThreadPolicy.availableProcessors()) }

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind): List<TextBlock> {
        return recognize(bitmap, kind, settingsRepository.get())
    }

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> =
        withModel(settings.paddleModelVersion) {
            withContext(Dispatchers.Default) {
                val adaptive = adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode)
                val detector = adaptive && MangaBubbleDetectionDebugEngine.isInstalled(context)
                val prototype = settings.developerOptionsEnabled && !detector && MangaBubbleSegmentationDebugEngine.isInstalled(context)
                val mask = MangaShapeAwareFramePolicy.decide(adaptive, settings.developerOptionsEnabled,
                    settings.ocrScreenshotSavingEnabled, detector, prototype)
                runFull(bitmap, settings, mask)
            }
        }

    suspend fun ensureReady() = ensureReady(settingsRepository.get().paddleModelVersion)

    internal suspend fun ensureReady(version: PaddleModelVersion) { withModel(version) { } }

    internal suspend fun <T> withModel(version: PaddleModelVersion, work: suspend () -> T): T =
        modelUse.run(version, { withContext(Dispatchers.IO) { openModels(version) } }, work)

    private fun openModels(version: PaddleModelVersion) {
        val last = active
        if (paddleSessionReadinessDecision(version, last?.version, last != null, last != null).reuseLoadedSessions) return
        releaseSessions()
        val installed = modelInstaller.checkInstalled(version) ?: throw ModelNotReadyException(context.getString(R.string.err_paddle_not_ready))
        val dictionary = installed.keys.useLines { stream ->
            when (installed.keys.extension.lowercase(Locale.ROOT)) {
                "yml", "yaml" -> readPaddleDictionary(stream)
                else -> stream.map(String::trim).filter(String::isNotEmpty).toList()
            }
        }
        check(dictionary.isNotEmpty()) { "Missing recognition alphabet for " + version.name }
        val runtime = OrtEnvironment.getEnvironment()
        OrtSession.SessionOptions().use { options ->
            options.setIntraOpNumThreads(ortThreads)
            val det = runtime.createSession(installed.det.absolutePath, options)
            try {
                val rec = runtime.createSession(installed.rec.absolutePath, options)
                try {
                    active = Loaded(version, runtime, det, rec, dictionary)
                } catch (failure: Throwable) {
                    rec.close()
                    throw failure
                }
            } catch (failure: Throwable) {
                det.close()
                throw failure
            }
        }
        Timber.i("Paddle %s ready, %d dictionary entries, %d OCR threads", version.name, dictionary.size, ortThreads)
    }

    private suspend fun runFull(bitmap: Bitmap, settings: Settings, selection: MangaShapeAwareFramePolicy.Decision): List<TextBlock> {
        val id = runCounter.incrementAndGet()
        val started = SystemClock.elapsedRealtime()
        val mask = if (selection.analyzeFrame) MangaProbabilityMaskAccumulator(bitmap.width, bitmap.height) else null
        val evidence = detectQuadsForRecognition(bitmap, settings.dbnetProbThresh, settings.dbnetBoxScoreThresh,
            settings.dbnetUnclipRatio, settings.paddleDetectionProfile, id, mask)
        val sorted = evidence.sortedWith(compareBy({ it.centerY }, { it.centerX }))
        currentCoroutineContext().ensureActive()
        val rectangles = sorted.map { q ->
            val b = q.axisAlignedBounds()
            BubbleClusterer.IntRect(b[0].coerceIn(0, bitmap.width), b[1].coerceIn(0, bitmap.height),
                b[2].coerceIn(0, bitmap.width), b[3].coerceIn(0, bitmap.height))
        }
        val report = if (mask == null || sorted.isEmpty()) null else try {
            val bubbles = BubbleClusterer.cluster(rectangles, bitmap.width, bitmap.height, gap = 0, pad = 0)
            dumpMangaMaskDebugSet(context, bitmap, sorted, bubbles, mask.snapshot(), 0, 0, selection.analyzeFrame,
                selection.createDelayedSession, selection.useDetectorGuidedPatches, selection.runBoxDetector, selection.runLegacySegmentation)
        } catch (cancelled: kotlinx.coroutines.CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Could not attach the optional shape overlay")
            null
        } catch (missing: LinkageError) {
            Timber.w(missing, "Optional shape analysis runtime unavailable")
            null
        }
        if (sorted.isEmpty()) return emptyList()
        val job = currentCoroutineContext()
        val candidates = recognizeQuads(bitmap, sorted.mapIndexed { index, quad -> index to quad }, id) { job.ensureActive() }
        val arabic = loadedVersion == PaddleModelVersion.V5_ARABIC
        val acceptedIndices = ArrayList<Int>()
        val rows = ArrayList<TextBlock>()
        for (i in sorted.indices) {
            val r = rectangles[i]
            val recognition = paddleRecognizedText(candidates[i])
            if (logRepository.verboseEnabled) Timber.d("Paddle row %d: %s", i, paddleLogTextStats(recognition.text).toLogString())
            val text = recognition.text.trim()
            if (r.right <= r.left || r.bottom <= r.top || !PaddleRecognitionAcceptancePolicy.accepts(text, recognition.confidence)) continue
            val box = Rect(r.left, r.top, r.right, r.bottom)
            candidates[i]?.attachedMark?.let { mark ->
                val part = rectangles[mark.index]
                box.union(part.left, part.top, part.right, part.bottom)
                box.union(mark.ink)
            }
            val orientation = if (!arabic) null else if (TesseractTextPolicy.rtl(text)) TextOrientation.HORIZONTAL_RTL else TextOrientation.HORIZONTAL_LTR
            acceptedIndices.add(i)
            rows.add(TextBlock(text, box, recognition.confidence, recognizedLanguage = if (arabic) TesseractTextPolicy.language(text) else "auto",
                layoutOrientation = orientation, regionGranularity = if (arabic) TextRegionGranularity.LINE else TextRegionGranularity.UNKNOWN,
                sourceBoxes = listOf(Rect(box))))
        }
        report?.delayedMaskInput?.let { input ->
            val kept = acceptedIndices.toHashSet()
            acceptedIndices.mapNotNullTo(kept) { candidates[it]?.attachedMark?.index }
            val xScale = input.width.toFloat() / bitmap.width
            val yScale = input.height.toFloat() / bitmap.height
            val protected = rectangles.mapIndexedNotNull { i, r ->
                if (i in kept) null else BubbleClusterer.IntRect(kotlin.math.floor(r.left * xScale).toInt(),
                    kotlin.math.floor(r.top * yScale).toInt(), kotlin.math.ceil(r.right * xScale).toInt().coerceAtMost(input.width),
                    kotlin.math.ceil(r.bottom * yScale).toInt().coerceAtMost(input.height))
            }
            job.ensureActive()
            shapeAwareSessionStore.manager.publish(input.copy(protectedSourceBounds = protected))
        }
        val memberDetectionIndices = report?.detectorGuidedMasks?.memberDetectionIndices
        val grouped = when {
            arabic -> preparePaddleArabicParagraphs(rows)
            settings.mergeAdjacentBlocks && memberDetectionIndices != null && memberDetectionIndices.size == sorted.size ->
                BubbleTextBlockRegrouper.regroup(rows, acceptedIndices.map { memberIndex -> memberDetectionIndices[memberIndex] })
            else -> rows
        }
        if (logRepository.verboseEnabled) {
            logRepository.info(dev.clickn.translate.data.LogRepository.Category.OCR,
                "Paddle " + loadedVersion + " (" + settings.paddleDetectionProfile + "): " + sorted.size + " detections, " +
                    grouped.size + " results, " + (SystemClock.elapsedRealtime() - started) + " ms")
        }
        return grouped
    }

    private fun detectQuadsForRecognition(
        bitmap: Bitmap, binThresh: Float, scoreThresh: Float, unclipRatio: Float, profile: PaddleDetectionProfile,
        runId: Long, probabilityMask: MangaProbabilityMaskAccumulator? = null,
    ): List<DBPostprocessor.Quad> {
        fun scan(input: Bitmap, x: Int, y: Int, label: String): List<DBPostprocessor.Quad> {
            val sink: ((Array<FloatArray>, Float, Float) -> Unit)? = probabilityMask?.let { masks ->
                { heat, sx, sy -> masks.merge(heat, sx, sy, x, y, binThresh) }
            }
            val quads = detectQuads(input, binThresh, scoreThresh, unclipRatio, profile, runId, label, sink,
                retainSupport = loadedVersion == PaddleModelVersion.V5_KOREAN,
                splitTextColumns = loadedVersion == PaddleModelVersion.V6_SMALL)
            return if (x == 0 && y == 0) quads else quads.map { it.offsetBy(x.toFloat(), y.toFloat()) }
        }
        val full = scan(bitmap, 0, 0, "full")
        val evidence = if (MangaOcrTiling.shouldUseTiles(bitmap.width, bitmap.height, profile)) {
            val fine = ArrayList<DBPostprocessor.Quad>()
            for (tile in MangaOcrTiling.tilesFor(bitmap.width, bitmap.height)) {
                withOcrDerivative(bitmap, { Bitmap.createBitmap(it, tile.left, tile.top, tile.width, tile.height) }, Bitmap::recycle) {
                    fine.addAll(scan(it, tile.left, tile.top, "tile[$tile]"))
                }
            }
            fine.addAll(full)
            dedupePaddleQuads(fine)
        } else full
        return recoverLargeTextQuads(bitmap, evidence, binThresh, scoreThresh, unclipRatio, profile, runId, probabilityMask)
    }

    private data class Heat(val rows: Array<FloatArray>, val sx: Float, val sy: Float)

    private fun recoverLargeTextQuads(image: Bitmap, detected: List<DBPostprocessor.Quad>, threshold: Float,
                                      score: Float, expansion: Float, profile: PaddleDetectionProfile, runId: Long,
                                      masks: MangaProbabilityMaskAccumulator?): List<DBPostprocessor.Quad> {
        if (detected.isEmpty()) return detected
        val limit = PaddleMultiScaleDetectionPolicy.coarseLimit(loadedVersion, PaddleDetectionSizing.plan(image.width, image.height, profile))
            ?: return detected
        var heat: Heat? = null
        val sink: ((Array<FloatArray>, Float, Float) -> Unit)? = if (masks == null) null else { p, x, y -> heat = Heat(p, x, y) }
        return try {
            val coarse = detectQuads(image, threshold, score, expansion, profile, runId, "coarse", sink, maxSideOverride = limit)
            val selection = PaddleMultiScaleDetectionPolicy.select(detected, coarse)
            if (selection.recovered.isNotEmpty()) heat?.let { masks?.merge(it.rows, it.sx, it.sy, 0, 0, threshold, selection.recovered) }
            selection.quads
        } catch (cancelled: kotlinx.coroutines.CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Supplemental detector unavailable on run %d", runId)
            detected
        }
    }

    internal fun detectQuads(
        bitmap: Bitmap,
        binThresh: Float = DET_PROB_THRESH,
        scoreThresh: Float = DET_BOX_SCORE_THRESH,
        unclipRatio: Float = DET_UNCLIP_RATIO,
        profile: PaddleDetectionProfile = PaddleDetectionProfile.FAST,
        runId: Long? = null,
        passLabel: String = "full",
        probabilityMapObserver: ((
            probabilityMap: Array<FloatArray>,
            scaleX: Float,
            scaleY: Float,
        ) -> Unit)? = null,
        maxSideOverride: Int? = null,
        retainSupport: Boolean = false,
        splitTextColumns: Boolean = false,
    ): List<DBPostprocessor.Quad> {
        val session = detSession ?: return emptyList()
        val environment = env ?: return emptyList()
        val size = PaddleDetectionSizing.plan(bitmap.width, bitmap.height, profile, maxSideOverride)
        val call = detectCallCounter.incrementAndGet()
        val start = SystemClock.elapsedRealtimeNanos()
        val heat = withOcrDerivative(bitmap, {
            if (size.resized) Bitmap.createScaledBitmap(it, size.targetWidth, size.targetHeight, true) else it
        }, Bitmap::recycle) { image ->
            val w = image.width
            val h = image.height
            val elements = Math.multiplyExact(Math.multiplyExact(h, w), 3)
            detInputBufferPool.acquireFloat(elements).use { lease ->
                val data = lease.buffer
                packBitmap(image, data, 0, w, DET_BLUE, DET_GREEN, DET_RED)
                data.position(0)
                OnnxTensor.createTensor(environment, data, longArrayOf(1, 3, h.toLong(), w.toLong())).use { input ->
                    session.run(mapOf(session.inputNames.first() to input)).use { response ->
                        val result = response[0] as OnnxTensor
                        unpackPaddleHeatmap(result.floatBuffer, result.info.shape)
                    }
                }
            }
        }
        val evaluated = SystemClock.elapsedRealtimeNanos()
        val width = heat.firstOrNull()?.size ?: 0
        if (width == 0) return emptyList()
        val scale = PaddleDetectionSizing.outputScale(bitmap.width, bitmap.height, width, heat.size)
        probabilityMapObserver?.invoke(heat, scale.x, scale.y)
        val checkGap: ((Float, Int, Int) -> Boolean)? = if (splitTextColumns) {
            { x, y0, y1 -> isSourceSeparator(bitmap, x, y0, y1, scale) }
        } else null
        val quads = DBPostprocessor.extractQuads(heat, scale.x, scale.y, binThresh, scoreThresh, unclipRatio,
            retainSupport = retainSupport, columnCutValidator = checkGap)
        val finished = SystemClock.elapsedRealtimeNanos()
        Timber.tag(DBNET_DETAIL_TAG).d("detCall=%d run=%s pass=%s profile=%s inferenceUs=%d geometryUs=%d quads=%d",
            call, runId, passLabel, profile.name, (evaluated - start) / 1000, (finished - evaluated) / 1000, quads.size)
        if (logRepository.verboseEnabled) Timber.tag(DBNET_DETAIL_TAG).i("%s", paddleProbMapStats(heat, binThresh, scoreThresh).toLogString())
        return quads
    }

    private fun isSourceSeparator(image: Bitmap, x: Float, top: Int, bottom: Int, scale: PaddleDetectionOutputScale): Boolean {
        val column = (x * scale.x).toInt().coerceIn(0, image.width - 1)
        val left = maxOf(0, column - 1)
        val span = minOf(image.width, column + 2) - left
        val y = (top * scale.y).toInt().coerceIn(0, image.height - 1)
        val rows = kotlin.math.ceil(bottom * scale.y).toInt().coerceIn(y + 1, image.height) - y
        val pixels = IntArray(span * rows)
        image.getPixels(pixels, 0, span, left, y, span, rows)
        return isClearPaddleArgbSeparator(pixels)
    }

    private fun recognizeQuads(src: Bitmap, indexedQuads: List<Pair<Int, DBPostprocessor.Quad>>, runId: Long,
                               checkActive: () -> Unit = {}): Map<Int, PaddleRecognitionCandidate?> {
        val results = indexedQuads.associateTo(linkedMapOf<Int, PaddleRecognitionCandidate?>()) { it.first to null }
        val model = active ?: return results
        val byId = indexedQuads.toMap()
        return withPaddleCrops(indexedQuads, { (id, quad) ->
            checkActive()
            prepareRecognitionCrop(src, quad, id)
        }, { it.crop.recycle() }) { prepared ->
            for ((batchIndex, indices) in PaddleRecognitionBatchPolicy.plan(prepared.map { it.resizePlan.targetWidth }).withIndex()) {
                checkActive()
                val batch = indices.map(prepared::get)
                val candidates = try {
                    recognizeCropBatch(batch, model.recognizer, model.environment, runId, batchIndex)
                } catch (cancelled: kotlinx.coroutines.CancellationException) {
                    throw cancelled
                } catch (unsupported: Exception) {
                    Timber.w(unsupported, "Paddle batch %d rejected, using individual rows", batchIndex)
                    batch.map { row ->
                        checkActive()
                        recognizeCrop(row.crop, row.orientation, model.recognizer, model.environment, runId, row.boxIndex)
                    }
                }
                for ((i, row) in batch.withIndex()) results[row.boxIndex] = candidates[i]
            }
            if (model.version == PaddleModelVersion.V5_KOREAN)
                refineKoreanRecognitionCrops(prepared, byId, results, model, runId, checkActive)
            if (model.version == PaddleModelVersion.V5_ARABIC) {
                val latinBudget = ArabicLatinCropRefiner.Budget()
                val markBudget = ArabicWordMarks.Budget()
                for (row in prepared) {
                    checkActive()
                    val raw = results[row.boxIndex] ?: continue
                    val vowel = ArabicFathatanEvidence.refine(row.crop, raw, checkActive)
                    fun probe(word: Bitmap, compact: Boolean) =
                        recognizeCrop(word, row.orientation, model.recognizer, model.environment, runId, row.boxIndex, compact)
                    val latin = ArabicLatinCropRefiner.refine(row.crop, vowel, latinBudget, checkActive) { probe(it, false) }
                    results[row.boxIndex] = ArabicWordMarks.refine(src, byId.getValue(row.boxIndex), latin, markBudget, checkActive, ::probe)
                }
                ArabicWordMarks.rejoinDetachedMark(src, byId, results, markBudget, checkActive) { index, bitmap, compact ->
                    recognizeCrop(bitmap, PaddleCropOrientation.ORIGINAL, model.recognizer, model.environment, runId, index, compact)
                }
                // Vowels take priority. Use only remaining word probes for clipped leading letters.
                for (row in prepared) {
                    if (markBudget.exhausted) break
                    checkActive()
                    val line = results[row.boxIndex] ?: continue
                    results[row.boxIndex] = ArabicWordMarks.restoreInitial(src, byId.getValue(row.boxIndex), line,
                        markBudget, checkActive) { word, compact ->
                        recognizeCrop(word, row.orientation, model.recognizer, model.environment, runId, row.boxIndex, compact)
                    }
                }
            }
            results
        }
    }

    private fun refineKoreanRecognitionCrops(prepared: List<PreparedRecognitionCrop>, quads: Map<Int, DBPostprocessor.Quad>,
                                             results: MutableMap<Int, PaddleRecognitionCandidate?>, model: Loaded,
                                             run: Long, checkActive: () -> Unit) {
        val budget = PaddleRecognitionCropPolicy.Budget()
        for (row in prepared.sortedByDescending { it.crop.width.toLong() * it.crop.height }) {
            checkActive()
            val original = results[row.boxIndex] ?: continue
            if (!PaddleRecognitionCropPolicy.shouldRefine(original.score) || row.orientation != PaddleCropOrientation.ORIGINAL) continue
            val crop = row.crop
            if (crop.width < crop.height * 1.5f) continue
            val quad = quads[row.boxIndex] ?: continue
            val support = quad.support ?: continue
            if (!budget.reserve(crop.width, crop.height)) continue
            try {
                val warp = quadTransform(quad, crop.width, crop.height) ?: continue
                val p = corners(support)
                warp.mapPoints(p)
                if (p.any { !it.isFinite() }) continue
                val bound = PaddleRecognitionCropPolicy.Bounds(kotlin.math.floor(minOf(p[0],p[2],p[4],p[6])).toInt(),
                    kotlin.math.floor(minOf(p[1],p[3],p[5],p[7])).toInt(), kotlin.math.ceil(maxOf(p[0],p[2],p[4],p[6])).toInt() + 1,
                    kotlin.math.ceil(maxOf(p[1],p[3],p[5],p[7])).toInt() + 1)
                val pixels = IntArray(crop.width * crop.height)
                crop.getPixels(pixels, 0, crop.width, 0, 0, crop.width, crop.height)
                val ink = PaddleRecognitionCropPolicy.propose(crop.width, crop.height, pixels, bound) ?: continue
                val candidate = withOcrDerivative(crop,
                    { Bitmap.createBitmap(it, ink.left, ink.top, ink.width, ink.height) }, Bitmap::recycle) {
                    recognizeCrop(it, row.orientation, model.recognizer, model.environment, run, row.boxIndex)
                }
                if (candidate.text.isNotBlank() && PaddleRecognitionCropPolicy.accept(original.score, candidate.score))
                    results[row.boxIndex] = candidate
            } catch (cancelled: kotlinx.coroutines.CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                Timber.w(failure, "Keeping the first Korean reading for row %d", row.boxIndex)
            }
        }
    }

    private fun prepareRecognitionCrop(src: Bitmap, quad: DBPostprocessor.Quad, id: Int): PreparedRecognitionCrop? {
        val original = warpCropQuad(src, quad) ?: return null
        var owned = original
        try {
            val angle = paddleVerticalCropRotationDegrees(original.width, original.height)
            if (angle != null) {
                val turn = try {
                    Bitmap.createBitmap(original, 0, 0, original.width, original.height, Matrix().apply { setRotate(angle) }, true)
                } catch (invalid: IllegalArgumentException) { original }
                if (turn !== original) {
                    owned = turn
                    original.recycle()
                }
            }
            val pose = if (owned === original) PaddleCropOrientation.ORIGINAL else PaddleCropOrientation.ROTATED_90
            return PreparedRecognitionCrop(id, owned, pose, PaddleRecognitionSizing.plan(owned.width, owned.height))
        } catch (failure: Throwable) {
            owned.recycle()
            throw failure
        }
    }

    internal fun recognizeMangaMembers(src: Bitmap, quads: List<DBPostprocessor.Quad>,
                                       memberIndices: Collection<Int>): List<PaddleMangaLineRecognition> {
        val requested = memberIndices.toCollection(LinkedHashSet())
        val targeted = requested.mapNotNull { id -> quads.getOrNull(id)?.let { id to it } }
        val rows = recognizeQuads(src, targeted, runCounter.incrementAndGet())
        val version = loadedVersion?.name ?: "?"
        return requested.map { id ->
            val value = paddleRecognizedText(rows[id])
            PaddleMangaLineRecognition(id, value.text, value.confidence, version)
        }
    }

    private fun recognizeCropBatch(batch: List<PreparedRecognitionCrop>, session: OrtSession, e: OrtEnvironment,
                                   runId: Long, batchIndex: Int): List<PaddleRecognitionCandidate> =
        inferRows(batch, session, e, false).also { Timber.d("Paddle run %d batch %d rows %d", runId, batchIndex, it.size) }

    private fun recognizeCrop(crop: Bitmap, orientation: PaddleCropOrientation, session: OrtSession, e: OrtEnvironment,
                              runId: Long, boxIndex: Int, compactWordProbe: Boolean = false): PaddleRecognitionCandidate {
        val row = PreparedRecognitionCrop(boxIndex, crop, orientation, PaddleRecognitionSizing.plan(crop.width, crop.height))
        return inferRows(listOf(row), session, e, compactWordProbe).single()
            .also { Timber.d("Paddle run %d row %d score %.3f", runId, boxIndex, it.score) }
    }

    private fun inferRows(rows: List<PreparedRecognitionCrop>, session: OrtSession, environment: OrtEnvironment,
                          wordProbe: Boolean): List<PaddleRecognitionCandidate> {
        require(rows.isNotEmpty())
        val height = PaddleRecognitionSizing.TARGET_HEIGHT
        val contentWidth = rows.maxOf { it.resizePlan.targetWidth }
        val width = if (wordProbe) PaddleRecognitionSizing.arabicWordProbeWidth(contentWidth)
            else PaddleRecognitionSizing.tensorWidth(loadedVersion, contentWidth)
        val elements = 3 * height * width
        val started = SystemClock.elapsedRealtime()
        return detInputBufferPool.acquireFloat(Math.multiplyExact(elements, rows.size)).use { lease ->
            val data = lease.buffer
            for ((slot, row) in rows.withIndex()) {
                val target = row.resizePlan.targetWidth
                withOcrDerivative(row.crop, { image ->
                    if (image.width == target && image.height == height) image else Bitmap.createScaledBitmap(image, target, height, true)
                }, Bitmap::recycle) { image ->
                    packBitmap(image, data, slot * elements, width, REC_CHANNEL, REC_CHANNEL, REC_CHANNEL)
                }
            }
            data.position(0)
            val shape = longArrayOf(rows.size.toLong(), 3L, height.toLong(), width.toLong())
            OnnxTensor.createTensor(environment, data, shape).use { tensor ->
                session.run(mapOf(session.inputNames.first() to tensor)).use { values ->
                    val logits = values[0] as OnnxTensor
                    val dims = logits.info.shape
                    require(dims.size == 3 && dims[0] == rows.size.toLong() && dims[1] in 0..Int.MAX_VALUE.toLong() &&
                        dims[2] in 1..Int.MAX_VALUE.toLong()) { "Unexpected CTC output shape: " + dims.contentToString() }
                    val steps = dims[1].toInt()
                    val classes = dims[2].toInt()
                    val buffer = logits.floatBuffer
                    require(buffer.remaining().toLong() == rows.size.toLong() * steps * classes)
                    val probabilities = FloatArray(classes)
                    val elapsed = SystemClock.elapsedRealtime() - started
                    rows.map { row ->
                        val decoded = decodePaddleScores(buffer, steps, probabilities, keys, loadedVersion == PaddleModelVersion.V5_ARABIC, fathatanClass)
                        PaddleRecognitionCandidate(decoded.text, decoded.confidence, row.orientation, row.resizePlan.targetWidth,
                            row.resizePlan.naturalWidth, row.resizePlan.capped, steps, classes, decoded.nonBlank, decoded.unknown,
                            decoded.emitted, elapsed, width, decoded.tokens)
                    }
                }
            }
        }
    }

    private fun corners(q: DBPostprocessor.Quad) =
        floatArrayOf(q.p0.x, q.p0.y, q.p1.x, q.p1.y, q.p2.x, q.p2.y, q.p3.x, q.p3.y)

    private fun quadTransform(q: DBPostprocessor.Quad, width: Int, height: Int): Matrix? {
        val w = width.toFloat()
        val h = height.toFloat()
        val rect = floatArrayOf(0f, 0f, w, 0f, w, h, 0f, h)
        return Matrix().takeIf { it.setPolyToPoly(corners(q), 0, rect, 0, 4) }
    }

    private fun warpCropQuad(src: Bitmap, quad: DBPostprocessor.Quad): Bitmap? {
        val p = corners(quad)
        if (p.any { !it.isFinite() }) return null
        fun edge(i: Int, j: Int) = kotlin.math.hypot(p[i] - p[j], p[i+1] - p[j+1]).toInt().coerceAtLeast(2)
        val width = maxOf(edge(0, 2), edge(4, 6))
        val height = maxOf(edge(0, 6), edge(2, 4))
        if (maxOf(width, height) > 4096) return null
        val warp = quadTransform(quad, width, height) ?: return null
        val frame = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        try {
            Canvas(frame).drawBitmap(src, warp, WARP_PAINT)
            return frame
        } catch (failure: Throwable) {
            frame.recycle()
            throw failure
        }
    }

    private fun packBitmap(image: Bitmap, data: FloatBuffer, offset: Int, stride: Int,
                           blue: FloatArray, green: FloatArray, red: FloatArray) {
        packPaddlePixels(data, offset, image.width, image.height, stride, blue, green, red) { first, count, pixels ->
            image.getPixels(pixels, 0, image.width, 0, first, image.width, count)
        }
    }

    override fun close() = modelUse.close()

    private fun releaseSessions() {
        val old = active
        active = null
        if (old != null) {
            runCatching { old.recognizer.close() }.onFailure { Timber.w(it, "Paddle recognizer close failed") }
            runCatching { old.detector.close() }.onFailure { Timber.w(it, "Paddle detector close failed") }
        }
        detInputBufferPool.clear()
    }

    companion object {
        private const val DBNET_DETAIL_TAG = "DBNetDetail"
        private const val DET_PROB_THRESH = 0.3f
        private const val DET_BOX_SCORE_THRESH = 0.6f
        private const val DET_UNCLIP_RATIO = 1.6f
        private fun normalizedChannel(mean: Float, std: Float) = FloatArray(256) { (it / 255f - mean) / std }
        private val DET_BLUE = normalizedChannel(.485f, .229f)
        private val DET_GREEN = normalizedChannel(.456f, .224f)
        private val DET_RED = normalizedChannel(.406f, .225f)
        private val REC_CHANNEL = normalizedChannel(.5f, .5f)
        private val WARP_PAINT = Paint().apply {
            isAntiAlias = true
            isFilterBitmap = true
            isDither = true
        }
    }
}

internal inline fun <I, T : Any, R> withPaddleCrops(inputs: List<I>, acquire: (I) -> T?, release: (T) -> Unit,
                                                        work: (List<T>) -> R): R {
    val owned = ArrayList<T>(inputs.size)
    try {
        for (element in inputs) acquire(element)?.let(owned::add)
        return work(owned)
    } finally {
        for (i in owned.indices.reversed()) release(owned[i])
    }
}

internal fun unpackPaddleHeatmap(data: FloatBuffer, shape: LongArray): Array<FloatArray> {
    require(shape.size == 4 && shape[0] == 1L && shape[1] == 1L && shape[2] in 0..Int.MAX_VALUE.toLong() &&
        shape[3] in 0..Int.MAX_VALUE.toLong() && shape[2] * shape[3] == data.remaining().toLong()) {
        "Unexpected DB detector output dimensions: " + shape.contentToString()
    }
    if (shape[2] == 0L || shape[3] == 0L) return emptyArray()
    return Array(shape[2].toInt()) { FloatArray(shape[3].toInt()).also(data::get) }
}

internal data class PaddleDecoded(val text: String, val confidence: Float, val nonBlank: Int, val unknown: Int,
                                  val emitted: Int, val tokens: List<PaddleCtcToken>)

/** Consumes a single CTC batch item. Keep leading-frame confidence and alignment; retain a
 * separate vowel confidence peak for the Arabic diacritic check. */
internal fun decodePaddleScores(input: FloatBuffer, steps: Int, row: FloatArray, dictionary: List<String>,
                                arabic: Boolean, fathatanIndex: Int): PaddleDecoded {
    require(row.isNotEmpty() && steps >= 0 && steps.toLong() * row.size <= input.remaining())
    var lastClass = -1
    var runs = 0
    var missing = 0
    var emitted = 0
    var sum = 0f
    val text = StringBuilder()
    val vowels = if (arabic) ArrayList<PaddleCtcToken>() else null
    repeat(steps) { step ->
        input.get(row)
        var winner = 0
        var score = Float.NEGATIVE_INFINITY
        for (k in row.indices) {
            val value = row[k]
            if (value.isFinite() && value > score) {
                score = value
                winner = k
            }
        }
        val changed = winner != lastClass
        lastClass = winner
        if (winner == 0) return@repeat
        if (!changed) {
            val previous = vowels?.lastOrNull()
            if (previous != null && winner in 1..dictionary.size && score > previous.peakConfidence &&
                previous.text.singleOrNull()?.let { it in '\u064e'..'\u0651' } == true) {
                vowels[vowels.lastIndex] = previous.copy(peakConfidence = score)
            }
            return@repeat
        }
        runs++
        val symbol = when {
            winner <= dictionary.size -> dictionary[winner - 1]
            winner == dictionary.size + 1 -> " "
            else -> { missing++; return@repeat }
        }
        text.append(symbol)
        sum += score
        emitted++
        if (vowels != null) {
            val alternate = if (symbol == ArabicFathatanEvidence.FATHA && fathatanIndex in 1 until row.size)
                row[fathatanIndex].takeIf(Float::isFinite) ?: 0f else 0f
            vowels.add(PaddleCtcToken(symbol, step, score, alternate))
        }
    }
    val visual = text.toString()
    return PaddleDecoded(if (arabic) arabicCtcLogicalText(visual) else visual, if (emitted == 0) 0f else sum / emitted,
        runs, missing, emitted, vowels.orEmpty())
}

/** Direct BGR input in bounded stripes. Right padding must also be rewritten for reused buffers. */
internal inline fun packPaddlePixels(output: FloatBuffer, base: Int, width: Int, height: Int, stride: Int,
                                     blue: FloatArray, green: FloatArray, red: FloatArray,
                                     read: (firstRow: Int, count: Int, destination: IntArray) -> Unit) {
    require(width in 1..stride && height > 0 && base >= 0 && base.toLong() + 3L * height * stride <= output.limit())
    val rows = minOf(height, maxOf(1, 8192 / stride))
    val plane = height * stride
    val pixels = IntArray(rows * width)
    val b = FloatArray(rows * stride)
    val g = FloatArray(rows * stride)
    val r = FloatArray(rows * stride)
    var y = 0
    while (y < height) {
        val count = minOf(rows, height - y)
        read(y, count, pixels)
        var src = 0
        for (line in 0 until count) for (x in 0 until width) {
            val rgb = pixels[src++]
            val i = line * stride + x
            b[i] = blue[rgb and 255]
            g[i] = green[rgb ushr 8 and 255]
            r[i] = red[rgb ushr 16 and 255]
        }
        val dest = base + y * stride
        val chunk = count * stride
        output.position(dest)
        output.put(b, 0, chunk)
        output.position(dest + plane)
        output.put(g, 0, chunk)
        output.position(dest + plane * 2)
        output.put(r, 0, chunk)
        y += count
    }
}

/** The caller owns this temporary bitmap strip and can reuse its storage for luminance. */
internal fun isClearPaddleArgbSeparator(pixels: IntArray): Boolean {
    for (i in pixels.indices) {
        val color = pixels[i]
        val red = color ushr 16 and 255
        val green = color ushr 8 and 255
        val blue = color and 255
        pixels[i] = (77 * red + 150 * green + 29 * blue) ushr 8
    }
    return PaddleTextColumnSplitPolicy.clearSeparator(pixels)
}

/** Same-version callers share the sessions. A model switch waits for every existing native operation. */
internal class PaddleModelUse<V : Any>(private val dispose: () -> Unit) {
    private val admission = Mutex()
    private val state = Any()
    private var version: V? = null
    private var users = 0
    private var closing = false
    private var drained = CompletableDeferred<Unit>().apply { complete(Unit) }

    suspend fun <T> run(request: V, initialize: suspend () -> Unit, operation: suspend () -> T): T {
        admission.withLock {
            val wait = synchronized(state) { drained.takeIf { users != 0 && (version != request || closing) } }
            wait?.await()
            val load = synchronized(state) {
                if (users == 0) drained = CompletableDeferred()
                users++
                version != request
            }
            if (load) {
                try {
                    initialize()
                    synchronized(state) { version = request }
                } catch (error: Throwable) {
                    synchronized(state) { closing = true }
                    leave()
                    throw error
                }
            }
        }
        return try { operation() } finally { leave() }
    }

    private fun leave() = synchronized(state) {
        if (--users == 0) {
            try {
                if (closing) reset()
            } finally { drained.complete(Unit) }
        }
    }

    fun close() = synchronized(state) {
        if (users == 0) reset() else closing = true
    }

    private fun reset() {
        version = null
        closing = false
        dispose()
    }
}
