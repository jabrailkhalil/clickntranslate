package dev.clickn.translate.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.graphics.Rect
import android.os.Build
import android.os.Debug
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.os.Trace
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.R
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.MangaOcrAdvancedSettingsPolicy
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.adaptiveOverlayActive
import dev.clickn.translate.data.dbnetUnclipRatioFor
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.DBPostprocessor.Quad
import dev.clickn.translate.util.CpuThreadPolicy
import dev.clickn.translate.util.DecoderStepTimingSample
import dev.clickn.translate.util.InferenceDiagnostics
import dev.clickn.translate.util.InferenceRuntimeSnapshot
import dev.clickn.translate.util.ReusableDirectBufferPool
import java.io.Closeable
import java.io.File
import java.nio.FloatBuffer
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.coroutineContext
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber

/** Read the last decoder timestep in each batch row without materialising the preceding rows
 * as nested Java arrays. A duplicate preserves callers' buffer position. */
internal fun mangaLastStepPredictions(output: FloatBuffer, shape: LongArray, rows: Int, debug: Boolean): List<MangaTokenPrediction> {
    require(rows > 0 && shape.size == 3 && shape[0] == rows.toLong())
    val length = checkedTensorElements(shape)
    require(output.remaining() >= length)
    val vocab = shape[2].toInt()
    val stride = length / rows
    val cursor = output.duplicate()
    val scores = arrayOf(FloatArray(vocab))
    return List(rows) { row ->
        cursor.position(output.position() + (row + 1) * stride - vocab)
        cursor.get(scores[0])
        mangaTokenPrediction(scores, debug)
    }
}

private fun checkedTensorElements(shape: LongArray): Int {
    var result = 1
    for (dimension in shape) {
        require(dimension > 0 && dimension <= Int.MAX_VALUE / result.toLong()) { "Unsupported OCR tensor size" }
        result *= dimension.toInt()
    }
    return result
}

private inline fun <T> section(stage: MangaOcrTraceStage, index: Int? = null, action: () -> T): T {
    val label = MangaOcrTracePolicy.sectionName(stage, index)
    Trace.beginSection(label)
    return try {
        action()
    } finally {
        Trace.endSection()
    }
}

private class Network(val session: OrtSession, val options: OrtSession.SessionOptions) : Closeable {
    override fun close() { try { session.close() } finally { options.close() } }
}

/** Both sessions share one lifetime. An in-flight decode retains its original input names,
 * dictionary and native tensors if settings unload the engine concurrently. */
private class MangaNetworks(val environment: OrtEnvironment, val encoder: Network, val decoder: Network, val vocab: List<String>) : Closeable {
    val buffers = ReusableDirectBufferPool(2, 2)
    val warmup = Mutex()
    var warmed = false
    var inUse = 0
    var retired = false
    private fun choose(names: Set<String>, vararg wanted: String): String =
        wanted.firstOrNull { it in names } ?: names.firstOrNull() ?: error("OCR model declares no inputs or outputs")
    val encoded = choose(encoder.session.outputNames, "last_hidden_state", "hidden_states", "output_0")
    val ids = choose(decoder.session.inputNames, "input_ids", "decoder_input_ids")
    val states = choose(decoder.session.inputNames, "encoder_hidden_states", "encoder_outputs", "last_hidden_state")
    override fun close() {
        buffers.clear()
        try { decoder.close() } finally { encoder.close() }
    }
}

@Singleton
class MangaOcrEngine @Inject constructor(@ApplicationContext private val context: Context, private val paddle: PaddleOcrEngine,
    private val installer: MangaOcrModelInstaller, private val settingsRepository: SettingsRepository,
    @Suppress("UNUSED_PARAMETER") logRepository: LogRepository, private val shapeAwareSessionStore: ShapeAwareBubbleSessionStore) : OcrEngine {
    companion object {
        const val PAD_ID = 0
        const val UNK_ID = 1
        const val CLS_ID = 2
        const val SEP_ID = 3
        const val MASK_ID = 4
        const val IMG_SIZE = 224
        const val MAX_TOKENS = 48
        const val CLUSTER_GAP_PX = 18
        private const val plane = IMG_SIZE * IMG_SIZE
        private val normalized = FloatArray(256) { (it / 255f - .5f) / .5f }
    }
    private val init = Mutex()
    private val guard = Any()
    private var networks: MangaNetworks? = null
    private var generation = 0L
    private val threads by lazy { CpuThreadPolicy.select(CpuThreadPolicy.availableProcessors()) }
    private val grayFilter by lazy {
        ColorMatrixColorFilter(floatArrayOf(.299f,.587f,.114f,0f,0f, .299f,.587f,.114f,0f,0f,
            .299f,.587f,.114f,0f,0f, 0f,0f,0f,1f,0f))
    }

    private fun open(env: OrtEnvironment, model: File): Network {
        val directory = requireNotNull(model.parentFile)
        val name = MangaOcrStartupPolicy.optimizedCacheFileName(model.name, model.length(), model.lastModified(),
            "cpu-all-t" + threads + "-ort" + env.version)
        val cache = File(directory, name)
        directory.listFiles()?.filter { it != cache && MangaOcrStartupPolicy.isOptimizedCacheFileFor(model.name, it.name) }
            ?.forEach { if (!it.delete()) Timber.w("Manga obsolete cache retained: %s", it.name) }
        fun openFile(file: File, level: OrtSession.SessionOptions.OptLevel, target: File? = null): Network {
            val options = OrtSession.SessionOptions()
            try {
                options.setOptimizationLevel(level)
                options.setIntraOpNumThreads(threads)
                if (target != null) runCatching { options.setOptimizedModelFilePath(target.absolutePath) }
                    .onFailure { Timber.w(it, "Manga model cache unavailable") }
                return Network(env.createSession(file.absolutePath, options), options)
            } catch (failure: Throwable) {
                options.close()
                throw failure
            }
        }
        if (cache.isFile && MangaOcrStartupPolicy.isReusableOptimizedCache(cache.length())) {
            try { return openFile(cache, OrtSession.SessionOptions.OptLevel.NO_OPT) }
            catch (failure: Exception) { Timber.w(failure, "Manga invalid cache %s", cache.name); cache.delete() }
        }
        // Caching is optional. Read-only imported model files must still be usable.
        val temp = runCatching { File.createTempFile(".manga-optimized-", ".onnx", directory) }.getOrNull()
        try {
            val loaded = openFile(model, OrtSession.SessionOptions.OptLevel.ALL_OPT, temp)
            if (temp != null && MangaOcrStartupPolicy.isReusableOptimizedCache(temp.length()) && !temp.renameTo(cache)) {
                Timber.w("Manga cache could not be published: %s", cache.name)
            }
            return loaded
        } finally { temp?.delete() }
    }

    private suspend fun acquire(): MangaNetworks = init.withLock {
        val revision = synchronized(guard) {
            networks?.let { it.inUse++; return@withLock it }
            generation
        }
        val files = installer.checkInstalled() ?: throw ModelNotReadyException(context.getString(R.string.err_manga_ocr_not_ready))
        val words = files.vocab.readLines(Charsets.UTF_8).map { it.trim(' ', '\t', '\r', '\n') }
        if (words.size < 100 || words[PAD_ID] != "[PAD]" || words[CLS_ID] != "[CLS]" || words[SEP_ID] != "[SEP]") {
            throw ModelNotReadyException(context.getString(R.string.err_manga_ocr_not_ready) + " (vocab broken)")
        }
        val env = OrtEnvironment.getEnvironment()
        val encoder = open(env, files.encoder)
        val fresh = try {
            val decoder = open(env, files.decoder)
            try { MangaNetworks(env, encoder, decoder, words) } catch (failure: Throwable) { decoder.close(); throw failure }
        } catch (failure: Throwable) { encoder.close(); throw failure }
        synchronized(guard) {
            if (revision == generation) { fresh.inUse = 1; networks = fresh; return@withLock fresh }
        }
        fresh.close()
        throw CancellationException("OCR model unloaded during initialization")
    }

    private suspend inline fun <T> using(operation: (MangaNetworks) -> T): T {
        val model = acquire()
        try { return operation(model) } finally {
            val canFree = synchronized(guard) { model.inUse--; model.retired && model.inUse == 0 }
            if (canFree) model.close()
        }
    }

    override fun close() {
        val unused = synchronized(guard) {
            generation++
            val model = networks
            networks = null
            model?.retired = true
            model?.takeIf { it.inUse == 0 }
        }
        unused?.close()
    }
    suspend fun ensureReady() = withContext(Dispatchers.Default) { using { } }

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind): List<TextBlock> {
        return recognize(bitmap, kind, settingsRepository.get())
    }
    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> =
        withContext(Dispatchers.Default) {
            val start = snapshot(true, false)
            try { section(MangaOcrTraceStage.RUN) { runFull(bitmap, settings) } }
            finally { Timber.tag("MangaRuntimeDetail").i("run %s", InferenceDiagnostics.runtimeDelta(start, snapshot(true, true))) }
        }

    private fun framePolicy(settings: Settings) = MangaShapeAwareFramePolicy.decide(
        adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode), settings.developerOptionsEnabled,
        settings.ocrScreenshotSavingEnabled, MangaBubbleDetectionDebugEngine.isInstalled(context), MangaBubbleSegmentationDebugEngine.isInstalled(context))
    internal fun isShapeAwareRenderingEnabled(settings: Settings) = framePolicy(settings).createDelayedSession
    internal fun claimDelayedMaskDebugBatch(imageWidth: Int, imageHeight: Int, coordinateScale: Float, blocks: List<TextBlock>) =
        shapeAwareSessionStore.manager.claim(imageWidth, imageHeight, coordinateScale, blocks)
    internal suspend fun prepareDelayedMaskDebugBatch(batch: MangaDelayedMaskDebugSessionManager.Batch, blockIndices: Set<Int>) =
        shapeAwareSessionStore.manager.prepare(batch, blockIndices)
    internal suspend fun finishPreparedDelayedMaskDebugBatch(prepared: MangaDelayedMaskDebugSessionManager.Prepared,
        successfulBlockIndices: Set<Int>, translatedBlockTexts: Map<Int, String>, outputOrientation: TextOrientation,
        followBlockOrientations: Boolean, displayPatches: suspend (List<ShapeAwareBubblePatch>) -> Int) =
        shapeAwareSessionStore.manager.finish(prepared, successfulBlockIndices, translatedBlockTexts, outputOrientation, followBlockOrientations, displayPatches)
    internal suspend fun finishDelayedMaskDebugBatch(batch: MangaDelayedMaskDebugSessionManager.Batch,
        successfulBlockIndices: Set<Int>, translatedBlockTexts: Map<Int, String>, outputOrientation: TextOrientation,
        followBlockOrientations: Boolean, displayPatches: suspend (List<ShapeAwareBubblePatch>) -> Int) =
        shapeAwareSessionStore.manager.finish(batch, successfulBlockIndices, translatedBlockTexts, outputOrientation, followBlockOrientations, displayPatches)

    private fun snapshot(system: Boolean, closing: Boolean): InferenceRuntimeSnapshot {
        val timestamp = if (closing) SystemClock.elapsedRealtimeNanos() else 0L
        val id = Process.myTid()
        fun counter(name: String): Long? = if (system) runCatching { Debug.getRuntimeStat("art.gc.$name")?.toLongOrNull() }.getOrNull() else null
        val runtime = Runtime.getRuntime()
        val thermal = if (system && Build.VERSION.SDK_INT >= 29) runCatching {
            context.getSystemService(PowerManager::class.java)?.currentThermalStatus }.getOrNull() else null
        return InferenceRuntimeSnapshot(elapsedRealtimeNs = timestamp.takeIf { closing } ?: SystemClock.elapsedRealtimeNanos(),
            processCpuMs = Process.getElapsedCpuTime(), callerThreadCpuNs = Debug.threadCpuTimeNanos().takeIf { it >= 0 },
            callerThreadId = id, callerThreadName = Thread.currentThread().name, callerThreadPriority = runCatching { Process.getThreadPriority(id) }.getOrNull(),
            gcCount = counter("gc-count"), gcTimeMs = counter("gc-time"), blockingGcCount = counter("blocking-gc-count"),
            blockingGcTimeMs = counter("blocking-gc-time"), javaHeapUsedBytes = if (system) runtime.totalMemory() - runtime.freeMemory() else 0,
            nativeHeapAllocatedBytes = if (system) Debug.getNativeHeapAllocatedSize() else 0, thermalStatus = thermal)
    }

    private suspend fun detections(page: Bitmap, settings: Settings, mask: MangaProbabilityMaskAccumulator?, gap: Int): List<Quad> {
        fun scan(image: Bitmap, dx: Int, dy: Int, tag: String) = paddle.detectQuads(image, settings.dbnetProbThresh,
            settings.dbnetBoxScoreThresh, settings.dbnetUnclipRatioFor(OcrEngineKind.MANGA_OCR_JA), settings.paddleDetectionProfile,
            passLabel = tag, probabilityMapObserver = mask?.let { target -> { a, sx, sy ->
                target.merge(a, sx, sy, dx, dy, settings.dbnetProbThresh)
            } })
        val base = scan(page, 0, 0, "manga-full")
        if (!MangaOcrTiling.shouldUseTiles(page.width, page.height, settings.paddleDetectionProfile)) return base
        val extra = arrayListOf<Quad>()
        for (tile in MangaOcrTiling.tilesFor(page.width, page.height)) {
            coroutineContext.ensureActive()
            val cropped = Bitmap.createBitmap(page, tile.left, tile.top, tile.width, tile.height)
            try { extra += scan(cropped, tile.left, tile.top, "manga-tile[$tile]").map { it.offsetBy(tile.left.toFloat(), tile.top.toFloat()) } }
            finally { if (cropped !== page) cropped.recycle() }
        }
        return fuseMangaOcrQuads(base = base, tiled = extra, anchorGuardGap = gap)
    }

    private data class PagePlan(val quads: List<Quad>, val bounds: List<IntRect>, val entries: List<MangaOcrBubbleGroupingPolicy.Entry>,
        val crops: List<MangaOcrCropPlan>, val pending: MangaDelayedMaskDebugSessionManager.Input?)
    private suspend fun plan(page: Bitmap, settings: Settings): PagePlan {
        val w = page.width
        val h = page.height
        val mode = framePolicy(settings)
        val weights = if (mode.analyzeFrame) MangaProbabilityMaskAccumulator(w, h) else null
        val gap = MangaOcrAdvancedSettingsPolicy.effectiveBubbleClusterGap(settings.bubbleClusterGap)
        val padding = MangaOcrAdvancedSettingsPolicy.effectiveCropPaddingPx(settings.mangaOcrCropPaddingPx)
        val quads = section(MangaOcrTraceStage.DETECT) { detections(page, settings, weights, gap) }
        if (quads.isEmpty() && !mode.runBoxDetector) return PagePlan(quads, emptyList(), emptyList(), emptyList(), null)
        val bounds = quads.map {
            val b = it.axisAlignedBounds()
            IntRect(maxOf(0, b[0]), maxOf(0, b[1]), minOf(w, b[2]), minOf(h, b[3]))
        }
        val legacy = section(MangaOcrTraceStage.CLUSTER) { BubbleClusterer.cluster(rects = bounds, imgW = w, imgH = h, pad = padding, gap = gap) }
        val masks = if (weights == null) null else try {
            dumpMangaMaskDebugSet(context, page, quads, legacy, weights.snapshot(), gap, padding, mode.analyzeFrame,
                mode.createDelayedSession, mode.useDetectorGuidedPatches, mode.runBoxDetector, mode.runLegacySegmentation)
        } catch (cancelled: CancellationException) { throw cancelled
        } catch (failure: Exception) { Timber.w(failure, "Manga frame masks unavailable"); null }
        val grouping = MangaOcrBubbleGroupingPolicy.select(legacy, masks?.detectorGuidedRegroupedGroups.orEmpty(), bounds.size,
            mode.useDetectorGuidedPatches, masks?.detectorGuidedExcludedMemberIndices.orEmpty(), masks?.detectorGuidedFreeTextMemberIndices.orEmpty())
        val paragraphs = MangaFreeTextParagraphRegrouper.regroup(grouping.entries, bounds)
        val textBoxes = masks?.boxDetection?.textDetections.orEmpty()
        val verified = MangaOcrTextEvidencePolicy.filter(paragraphs.entries, textBoxes, masks?.boxDetection != null)
        val recovery = MangaTextRegionRecoveryPolicy.recover(verified, textBoxes, w, h)
        val evidence = recovery.evidence
        val entries = evidence.entries
        val split = entries.indices.filterTo(hashSetOf()) { i ->
            val e = entries[i]
            e.guidedSource == BubbleModelRegrouper.Source.LEGACY_FALLBACK && !e.paragraphRegrouped && i !in evidence.textSupportedEntryIndices
        }
        val crops = MangaOcrCropPlanner.plan(entries.map { it.bubble }, bounds, w, h, padding, split)
        Timber.tag("MangaOcrPerf").i("grouping source=%s quads=%d legacy=%d entries=%d crops=%d paragraphsMerged=%s recovered=%s dropped=%s",
            grouping.source, quads.size, legacy.size, entries.size, crops.size, paragraphs.mergedOriginalEntryIndices,
            recovery.recoveredDetectionIndices, evidence.droppedIndices)
        return PagePlan(quads, bounds, entries, crops, masks?.delayedMaskInput)
    }

    private fun mixed(page: Bitmap, quads: List<Quad>, plan: MangaOcrCropPlan, mangaText: String,
        cache: MutableMap<Int, PaddleMangaLineRecognition>, stats: MangaSequenceConfidence): MangaMixedScriptDecision {
        val ids = plan.bubble.memberIndices
        val missingMembers = ids.filterNot(cache::containsKey)
        if (missingMembers.isNotEmpty()) {
            try {
                for (line in paddle.recognizeMangaMembers(src = page, quads = quads, memberIndices = missingMembers)) cache[line.memberIndex] = line
            } catch (cancelled: CancellationException) { throw cancelled
            } catch (failure: Exception) { Timber.tag("MangaMixedScript").w(failure, "Targeted Paddle recognition failed for %s", missingMembers) }
        }
        val lines = ids.mapNotNull(cache::get)
        val result = MangaMixedScriptCorrectionPolicy.decide(mangaText, lines.map { MangaMixedScriptPaddleLine(it.text, it.confidence) })
        Timber.tag("MangaMixedScript").i("bubble=%d crop=%d members=%s confidence=%s manga=%s paddle=%s decision=%s",
            plan.sourceBubbleIndex, plan.cropIndex, ids, stats, mangaText, lines, result)
        return result
    }

    private data class Crop(val plan: MangaOcrCropPlan, val image: Bitmap)
    private data class Transcription(val text: String, val confidence: MangaSequenceConfidence)
    private suspend fun runFull(bitmap: Bitmap, settings: Settings): List<TextBlock> = using { model ->
        paddle.withModel(settings.paddleModelVersion) {
            val start = SystemClock.elapsedRealtime()
            val page = plan(bitmap, settings)
            val recognizedChunks = Array(page.entries.size) { arrayListOf<String>() }
            val paddleMixedScriptCache = mutableMapOf<Int, PaddleMangaLineRecognition>()
            val size = MangaOcrBatchPolicy.effectiveBatchSize(BuildConfig.MANGA_OCR_BATCH_SIZE)
            for (first in page.crops.indices step size) {
                coroutineContext.ensureActive()
                val chunk = arrayListOf<Crop>()
                try {
                    for (i in first until minOf(page.crops.size, first + size)) {
                        val p = page.crops[i]
                        val r = p.bubble.rect
                        if (r.width <= 0 || r.height <= 0 || r.left < 0 || r.top < 0 || r.right > bitmap.width || r.bottom > bitmap.height) continue
                        chunk.add(Crop(p, Bitmap.createBitmap(bitmap, r.left, r.top, r.width, r.height)))
                    }
                    if (chunk.isEmpty()) continue
                    val predictions = section(MangaOcrTraceStage.BUBBLE, first) {
                        try { transcribe(model, chunk.map { it.image }, first) }
                        catch (cancelled: CancellationException) { throw cancelled }
                        catch (failure: Exception) {
                            if (chunk.size == 1) throw failure
                            Timber.w(failure, "Manga model refused batch of %d, retrying per crop", chunk.size)
                            chunk.mapIndexed { i, crop -> transcribe(model, listOf(crop.image), first + i).single() }
                        }
                    }
                    for ((i, prediction) in predictions.withIndex()) {
                        val plan = chunk[i].plan
                        val mangaText = prediction.text.trim()
                        if (mangaText.isEmpty()) continue
                        val text = if (MangaMixedScriptCorrectionPolicy.requiresPaddleComparison(mangaText)) {
                            coroutineContext.ensureActive()
                            val decision = mixed(bitmap, page.quads, plan, mangaText, paddleMixedScriptCache, prediction.confidence)
                            decision.outputText ?: continue
                        } else mangaText
                        if (!shouldDropMangaOcrNoise(text, plan.bubble.rect, bitmap.width, bitmap.height)) {
                            recognizedChunks[plan.sourceBubbleIndex] += text
                        }
                    }
                } finally {
                    for (crop in chunk) if (crop.image !== bitmap) crop.image.recycle()
                }
            }
            fun IntRect.native() = Rect(left, top, right, bottom)
            val result = page.entries.mapIndexedNotNull { i, e ->
                val text = recognizedChunks[i].joinToString("").trim()
                if (text.isEmpty()) return@mapIndexedNotNull null
                val box = e.bubble.contentRect
                val sources = e.bubble.memberIndices.mapNotNull(page.bounds::getOrNull)
                TextBlock(text, box.native(), recognizedLanguage = "ja", layoutOrientation = inferSourceLayoutOrientation(sources, box),
                    sourceBoxes = sources.map { it.native() }, regionId = i, parentRegionId = e.modelBubbleIndex, regionGranularity = e.regionGranularity)
            }
            page.pending?.let(shapeAwareSessionStore.manager::publish)
            Timber.tag("MangaOcrPerf").i("run totalMs=%d frame=%dx%d crops=%d blocks=%d ortThreads=%d",
                SystemClock.elapsedRealtime() - start, bitmap.width, bitmap.height, page.crops.size, result.size, threads)
            result
        }
    }

    suspend fun prewarm() = withContext(Dispatchers.Default) {
        val settings = settingsRepository.get()
        using { model ->
            paddle.withModel(settings.paddleModelVersion) {
                model.warmup.withLock {
                    if (!MangaOcrStartupPolicy.shouldRunInferenceWarmup(model.warmed)) return@withLock
                    val metrics = context.resources.displayMetrics
                    val budget = MangaOcrStartupPolicy.inferenceWarmupPlan(metrics.widthPixels, metrics.heightPixels)
                    val detector = Bitmap.createBitmap(budget.detectorWidth, budget.detectorHeight, Bitmap.Config.ARGB_8888)
                    try {
                        detector.eraseColor(Color.WHITE)
                        paddle.detectQuads(detector, settings.dbnetProbThresh, settings.dbnetBoxScoreThresh,
                            settings.dbnetUnclipRatioFor(OcrEngineKind.MANGA_OCR_JA), settings.paddleDetectionProfile, passLabel = "manga-prewarm")
                    } finally { detector.recycle() }
                    val sample = Bitmap.createBitmap(IMG_SIZE, IMG_SIZE, Bitmap.Config.ARGB_8888)
                    try {
                        sample.eraseColor(Color.WHITE)
                        repeat(budget.encoderRuns) { index ->
                            coroutineContext.ensureActive()
                            // The warm-up budget is one decoder step across the encoder probes.
                            transcribe(model, listOf(sample), index, if (index < budget.decoderSteps) 1 else 0)
                        }
                        model.warmed = true
                    } finally { sample.recycle() }
                }
            }
        }
    }

    private class Timings {
        private val micros = linkedMapOf<String, Long>()
        inline fun <T> record(name: String, action: () -> T): T {
            val stamp = SystemClock.elapsedRealtimeNanos()
            try { return action() } finally { micros[name] = (micros[name] ?: 0) + (SystemClock.elapsedRealtimeNanos() - stamp) / 1000 }
        }
        override fun toString() = micros.toString()
    }

    private fun encode(model: MangaNetworks, crops: List<Bitmap>): OrtSession.Result {
        val samples = crops.size * plane * 3
        val t = Timings()
        val lease = t.record("acquire") { model.buffers.acquireFloat(samples) }
        return lease.use {
            val buffer = it.buffer
            val pixels = IntArray(plane)
            val channel = FloatArray(plane)
            val paint = Paint(Paint.FILTER_BITMAP_FLAG).apply { colorFilter = grayFilter }
            val gray = Bitmap.createBitmap(IMG_SIZE, IMG_SIZE, Bitmap.Config.ARGB_8888)
            try {
                val canvas = Canvas(gray)
                for ((i, crop) in crops.withIndex()) {
                    val scaled = t.record("scale") {
                        if (crop.width == IMG_SIZE && crop.height == IMG_SIZE) crop else Bitmap.createScaledBitmap(crop, IMG_SIZE, IMG_SIZE, true)
                    }
                    try {
                        t.record("gray") {
                            if (i > 0) gray.eraseColor(Color.TRANSPARENT)
                            canvas.drawBitmap(scaled, 0f, 0f, paint)
                        }
                    } finally { if (scaled !== crop) scaled.recycle() }
                    t.record("read") { gray.getPixels(pixels, 0, IMG_SIZE, 0, 0, IMG_SIZE, IMG_SIZE) }
                    t.record("normalizeNCHW") {
                        for (shift in 16 downTo 0 step 8) {
                            for (j in pixels.indices) channel[j] = normalized[pixels[j] ushr shift and 255]
                            buffer.put(channel)
                        }
                    }
                }
            } finally { gray.recycle() }
            buffer.flip()
            val input = t.record("tensor") {
                OnnxTensor.createTensor(model.environment, buffer, longArrayOf(crops.size.toLong(), 3, IMG_SIZE.toLong(), IMG_SIZE.toLong()))
            }
            input.use { tensor ->
                val encoded = t.record("infer") { model.encoder.session.run(mapOf("pixel_values" to tensor)) }
                Timber.tag("MangaEncoderDetail").i("batch=%d inputFloats=%d direct=%s reused=%s copied=%s us=%s",
                    crops.size, samples, buffer.isDirect, lease.reused, tensor.ownsBuffer(), t)
                encoded
            }
        }
    }

    private class Compact(val rows: IntArray, val tensor: OnnxTensor, val buffer: ReusableDirectBufferPool.FloatLease) : Closeable {
        override fun close() { try { tensor.close() } finally { buffer.close() } }
    }
    private fun compact(model: MangaNetworks, shape: LongArray, source: FloatBuffer, rows: IntArray): Compact {
        val batch = shape.first().toInt()
        require(batch > 0)
        val span = checkedTensorElements(shape) / batch
        val lease = model.buffers.acquireFloat(span * rows.size)
        try {
            val target = lease.buffer
            MangaHiddenRowCompactor.copyRows(source, batch, span, rows, target)
            target.flip()
            val compactShape = shape.copyOf().apply { this[0] = rows.size.toLong() }
            return Compact(rows, OnnxTensor.createTensor(model.environment, target, compactShape), lease)
        } catch (failure: Throwable) { lease.close(); throw failure }
    }

    private suspend fun transcribe(model: MangaNetworks, crops: List<Bitmap>, index: Int, maximumSteps: Int = MAX_TOKENS): List<Transcription> {
        require(crops.isNotEmpty())
        val encoder = section(MangaOcrTraceStage.ENCODER, index) { encode(model, crops) }
        encoder.use { result ->
            val hidden = result[model.encoded].orElseThrow { IllegalStateException("Manga encoder output missing") } as OnnxTensor
            val samples = crops.size
            val state = MangaGreedyBatchState(samples, MAX_TOKENS, CLS_ID, SEP_ID)
            val confidences = Array(samples) { arrayListOf<Float>() }
            val statistics = Timings()
            val logs = arrayListOf<DecoderStepTimingSample>()
            val statsStart = snapshot(false, false)
            var packed: Compact? = null
            var values: FloatBuffer? = null
            var reused = 0
            val activeSizes = IntArray(samples + 1)
            try {
                section(MangaOcrTraceStage.DECODER, index) {
                    while (!state.isComplete && logs.size < maximumSteps) {
                        coroutineContext.ensureActive()
                        val rows = state.activeRows()
                        activeSizes[rows.size]++
                        val inputLength = state.inputLength
                        val rowStates = if (rows.size == samples) hidden else {
                            if (packed?.rows?.contentEquals(rows) != true) {
                                packed?.close()
                                packed = null
                                packed = statistics.record("hiddenRows") {
                                    val data = values ?: hidden.floatBuffer.also { values = it }
                                    compact(model, hidden.info.shape, data, rows)
                                }
                            }
                            requireNotNull(packed).tensor
                        }
                        val idsBuffer = statistics.record("acquire") { model.buffers.acquireLong(rows.size * (MAX_TOKENS + 1)) }
                        val predictions = idsBuffer.use { lease ->
                            if (lease.reused) reused++
                            statistics.record("ids") { state.writeInput(lease.buffer, rows); lease.buffer.flip() }
                            val tokens = statistics.record("tensor") {
                                OnnxTensor.createTensor(model.environment, lease.buffer, longArrayOf(rows.size.toLong(), inputLength.toLong()))
                            }
                            tokens.use {
                                val tick = SystemClock.elapsedRealtimeNanos()
                                val outputs = model.decoder.session.run(mapOf(model.ids to it, model.states to rowStates))
                                outputs.use { outputsForStep ->
                                    val inferenceUs = (SystemClock.elapsedRealtimeNanos() - tick) / 1000
                                    logs.add(DecoderStepTimingSample(logs.size, inputLength, inferenceUs))
                                    val logits = outputsForStep[0] as OnnxTensor
                                    val data = statistics.record("readLogits") { logits.floatBuffer }
                                    statistics.record("predict") { mangaLastStepPredictions(data, logits.info.shape, rows.size, BuildConfig.DEBUG) }
                                }
                            }
                        }
                        for ((k, row) in rows.withIndex()) {
                            val token = predictions[k]
                            if (token.tokenId > MASK_ID && token.confidence.isFinite()) confidences[row].add(token.confidence)
                        }
                        state.accept(rows, IntArray(rows.size) { predictions[it].tokenId })
                    }
                }
            } finally { packed?.close() }
            val fromIds = statistics.record("decodeText") {
                List(samples) { row ->
                    val ids = state.tokenIds(row)
                    val text = buildString {
                        for (i in 1 until state.tokenLength(row)) {
                            val id = ids[i]
                            if (id > MASK_ID) model.vocab.getOrNull(id)?.let { append(it.removePrefix("##")) }
                        }
                    }
                    Transcription(text, mangaSequenceConfidence(confidences[row]))
                }
            }
            Timber.tag("MangaDecoderDetail").i("batch=%d active=%s reusedInputs=%d us=%s steps=%s runtime=%s",
                samples, activeSizes.contentToString(), reused, statistics, InferenceDiagnostics.summarizeDecoderSteps(logs),
                InferenceDiagnostics.runtimeDelta(statsStart, snapshot(false, true)))
            return fromIds
        }
    }
}
