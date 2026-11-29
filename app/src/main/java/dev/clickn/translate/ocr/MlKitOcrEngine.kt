// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import android.os.SystemClock
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import java.io.File
import java.io.IOException
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext
import timber.log.Timber

@Singleton
class MlKitOcrEngine @Inject constructor(@ApplicationContext private val context: Context) : OcrEngine {
    private enum class Script(val tag: String) { LATIN("latin"), JAPANESE("ja"), CHINESE("zh"), KOREAN("ko") }

    // Each install constructs four small leases. Only a requested script opens an SDK client.
    private val clients = Script.entries.associateWith { script ->
        BorrowedScriptClient(TextRecognizer::close) {
            when (script) {
                Script.JAPANESE -> TextRecognition.getClient(JapaneseTextRecognizerOptions.Builder().build())
                Script.CHINESE -> TextRecognition.getClient(ChineseTextRecognizerOptions.Builder().build())
                Script.KOREAN -> TextRecognition.getClient(KoreanTextRecognizerOptions.Builder().build())
                Script.LATIN -> TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
            }
        }
    }
    private val debugImages by lazy { JapaneseDebugImages(File(context.externalCacheDir ?: context.cacheDir, "mlkit_japanese_shadow")) }

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) = recognizeFrame(bitmap, kind, true)

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings) =
        recognizeFrame(bitmap, kind, !settings.mergeAdjacentBlocks)

    private suspend fun recognizeFrame(image: Bitmap, kind: OcrEngineKind, group: Boolean): List<TextBlock> {
        val script = when (kind) {
            OcrEngineKind.ML_KIT_LATIN -> Script.LATIN
            OcrEngineKind.ML_KIT_CHINESE -> Script.CHINESE
            OcrEngineKind.ML_KIT_KOREAN -> Script.KOREAN
            OcrEngineKind.TESSERACT_ARABIC -> error("Arabic recognition requires the configured Tesseract route")
            else -> Script.JAPANESE // Also the bootstrap pass for automatic script selection.
        }
        if (script == Script.JAPANESE) return recognizeJapanese(image)
        val rows = readSdk(image, script)
        return if (group) prepareMlKitParagraphBlocks(rows) else rows
    }

    private suspend fun recognizeJapanese(input: Bitmap): List<TextBlock> {
        val sizing = MlKitJapaneseInputPolicy.plan(input.width, input.height)
        return input.derived({ if (sizing.changed) Bitmap.createScaledBitmap(it, sizing.outputWidth, sizing.outputHeight, true) else it }) { image ->
            val visible = if (BuildConfig.DEBUG) {
                val glyphs = ArrayList<MlKitJapaneseGlyph>()
                val lines = readSdk(image, Script.JAPANESE, glyphs)
                repairJapanese(image, lines, glyphs)
            } else readSdk(image, Script.JAPANESE)
            if (!sizing.changed) visible else visible.map { it.copy(
                boundingBox = sizing.mapRectToInput(it.boundingBox), sourceBoxes = it.sourceBoxes.map(sizing::mapRectToInput)) }
        }
    }

    private suspend fun readSdk(image: Bitmap, script: Script, glyphs: MutableList<MlKitJapaneseGlyph>? = null): List<TextBlock> {
        val started = SystemClock.elapsedRealtime()
        val result = finishBorrowedOcrWork { clients.getValue(script).withClient { recognizer ->
            recognizer.process(InputImage.fromBitmap(image, 0)).await()
        } }
        return withContext(Dispatchers.Default) {
            val rows = buildList {
                for ((parent, block) in result.textBlocks.withIndex()) {
                    val initial = size
                    for (line in block.lines) {
                        val row = sdkLine(line, block.recognizedLanguage, script.tag, parent, size, glyphs)
                        if (row != null) add(row)
                    }
                    if (size == initial && block.text.isNotBlank()) block.boundingBox?.let { box ->
                        val language = MlKitTextResultPolicy.effectiveLanguage(null, block.recognizedLanguage, script.tag)
                        add(sdkBlock(block.text, box, language, parent, 0f, 0f, emptyList(), TextRegionGranularity.PARAGRAPH))
                    }
                }
            }
            Timber.i("ML Kit %s %dx%d returned %d rows in %d ms", script.tag, image.width, image.height,
                rows.size, SystemClock.elapsedRealtime() - started)
            rows
        }
    }

    private fun sdkLine(line: Text.Line, blockLanguage: String?, configured: String, parent: Int,
                        index: Int, glyphs: MutableList<MlKitJapaneseGlyph>?): TextBlock? {
        val box = line.boundingBox ?: return null
        if (line.text.isBlank()) return null
        val centers = ArrayList<MlKitGeometryPoint>()
        val elements = line.elements
        for (element in elements) for (symbol in element.symbols) symbol.boundingBox?.let {
            centers.add(it.midpoint())
            glyphs?.add(MlKitJapaneseGlyph(it.geometry(), index))
        }
        val points = if (centers.size >= 2) centers else elements.mapNotNull { it.boundingBox?.midpoint() }
        val language = MlKitTextResultPolicy.effectiveLanguage(line.recognizedLanguage, blockLanguage, configured)
        return sdkBlock(line.text, box, language, parent, line.angle,
            MlKitTextResultPolicy.confidence(line.confidence, elements.map { it.confidence }), points, TextRegionGranularity.LINE)
    }

    private fun sdkBlock(text: String, box: Rect, language: String, parent: Int, angle: Float,
                         confidence: Float, points: List<MlKitGeometryPoint>, kind: TextRegionGranularity): TextBlock =
        TextBlock(text = text, boundingBox = Rect(box), confidence = confidence, recognizedLanguage = language,
            layoutOrientation = MlKitTextResultPolicy.layoutOrientation(box.width(), box.height(), angle, language, points),
            sourceBoxes = listOf(Rect(box)), parentRegionId = parent, regionGranularity = kind)

    private suspend fun repairJapanese(image: Bitmap, first: List<TextBlock>, glyphs: List<MlKitJapaneseGlyph>): List<TextBlock> {
        val plan = MlKitJapaneseColumnPolicy.plan(glyphs, first.map { it.layoutOrientation })
        if (!plan.shouldRunShadowRecognition) return first
        val regions = MlKitJapaneseRegionPolicy.expand(plan.columns, first.map { it.boundingBox.geometry() })
        val revision = withContext(Dispatchers.IO) { debugImages.begin() }
        val repairs = ArrayList<MlKitJapaneseShadowRepair>()
        for ((index, region) in regions.withIndex()) {
            currentCoroutineContext().ensureActive()
            try {
                repairRegion(image, first, region, index, revision)?.let(repairs::add)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                Timber.w(failure, "Could not refine Japanese column %d", index + 1)
            }
        }
        return MlKitJapaneseShadowRepairPolicy.apply(first, repairs)
    }

    private suspend fun repairRegion(image: Bitmap, original: List<TextBlock>, candidate: MlKitJapaneseColumnCandidate,
                                     index: Int, revision: Long): MlKitJapaneseShadowRepair? {
        val lines = candidate.sourceLineIndices.asSequence().filter { it in original.indices }.distinct().sorted().toList()
        if (lines.isEmpty()) return null
        val crop = MlKitJapaneseColumnCropPolicy.plan(candidate, image.width, image.height)
        val box = crop.sourceBounds
        return image.derived({ Bitmap.createBitmap(it, box.left, box.top, box.width, box.height) }) { cut ->
            cut.derived({ if (crop.changed) Bitmap.createScaledBitmap(it, crop.outputWidth, crop.outputHeight, true) else it }) { upright ->
                val best = chooseReading(upright, candidate.memberIndices.size, index, revision)
                if (best == null || best.retainedBlocks.isEmpty()) null else {
                    val kept = best.retainedBlocks
                    val coordinates = kept.map { row -> MlKitJapaneseShadowRepairPolicy.mapNormalizedRectToSource(
                        row.boundingBox.geometry(), box, upright.width, upright.height).rect() }
                    val parents = lines.map { original[it] }
                    val replacement = TextBlock(text = buildString {
                        for (row in kept) for (c in row.text) if (c != '\n' && c != '\r') append(c)
                    }, boundingBox = candidate.bounds.rect(), confidence = best.confidence, recognizedLanguage = "ja",
                        layoutOrientation = TextOrientation.VERTICAL_RTL, sourceBoxes = coordinates,
                        parentRegionId = parents.map { it.parentRegionId }.distinct().singleOrNull(),
                        bubbleGroupId = parents.map { it.bubbleGroupId }.distinct().singleOrNull(),
                        regionGranularity = TextRegionGranularity.PARAGRAPH)
                    MlKitJapaneseShadowRepair(lines, replacement, best.score)
                }
            }
        }
    }

    private suspend fun chooseReading(upright: Bitmap, evidence: Int, index: Int, revision: Long): MlKitJapaneseShadowVariantEvaluation? {
        val variants = ArrayList<MlKitJapaneseShadowVariant>(3)
        var rotation = 0
        while (true) {
            currentCoroutineContext().ensureActive()
            val reading = upright.derived({ source ->
                if (rotation == 0) source else Bitmap.createBitmap(source, 0, 0, source.width, source.height,
                    Matrix().apply { setRotate(rotation.toFloat()) }, true)
            }) { rotated ->
                val name = when (rotation) { 90 -> "cw"; -90 -> "ccw"; else -> "upright" }
                withContext(Dispatchers.IO) { debugImages.save(revision, "region_${(index + 1).toString().padStart(2, '0')}_$name.png", rotated) }
                val result = readSdk(rotated, Script.JAPANESE)
                MlKitJapaneseShadowReadingPolicy.orderVerticalRtl(result, upright.width, upright.height, rotation)
            }
            Timber.d("Japanese column %d rotation %d upright geometry %s", index + 1, rotation,
                reading.joinToString(limit = 20) { it.boundingBox.toShortString() })
            variants += MlKitJapaneseShadowVariant(rotation, reading)
            val choice = MlKitJapaneseShadowSelectionPolicy.select(variants, evidence, upright.width, upright.height)
            rotation = when (MlKitJapaneseRotationFallbackPolicy.next(choice)) {
                MlKitJapaneseRotationFallback.STOP -> return choice.selected
                MlKitJapaneseRotationFallback.CLOCKWISE -> 90
                MlKitJapaneseRotationFallback.COUNTERCLOCKWISE -> -90
            }
        }
    }

    private inline fun <R> Bitmap.derived(allocate: (Bitmap) -> Bitmap, consume: (Bitmap) -> R): R =
        withOcrDerivative(this, allocate, Bitmap::recycle, consume)

    private fun Rect.midpoint() = MlKitGeometryPoint(exactCenterX(), exactCenterY())
    private fun Rect.geometry() = MlKitGeometryRect(left, top, right, bottom)
    private fun MlKitGeometryRect.rect() = Rect(left, top, right, bottom)

    override fun close() {
        for (lease in clients.values) runCatching { lease.close() }.onFailure { Timber.w(it, "ML Kit close failed") }
    }
}

/** Android may return the input for an unchanged crop or size. */
internal inline fun <T : Any, R> withOcrDerivative(input: T, allocate: (T) -> T, dispose: (T) -> Unit,
                                                      consume: (T) -> R): R {
    val derived = allocate(input)
    try { return consume(derived) }
    finally { if (derived !== input) dispose(derived) }
}

private class JapaneseDebugImages(private val directory: File) {
    private var revision = 0L
    @Synchronized fun begin(): Long {
        revision++
        try {
            if (directory.mkdirs() || directory.isDirectory) directory.listFiles()?.forEach {
                if (it.isFile && it.extension.equals("png", true)) it.delete()
            }
        } catch (error: SecurityException) {
            Timber.d(error, "Debug image directory is unavailable")
        }
        return revision
    }

    fun save(id: Long, name: String, image: Bitmap) {
        var temporary: File? = null
        try {
            val file = File.createTempFile("column-", ".partial", directory)
            temporary = file
            val encoded = file.outputStream().buffered().use { image.compress(Bitmap.CompressFormat.PNG, 100, it) }
            synchronized(this) {
                if (encoded && revision == id && !file.renameTo(File(directory, name))) Timber.d("Debug image unavailable: %s", name)
            }
        } catch (error: IOException) {
            Timber.d(error, "Could not store Japanese recognition diagnostics")
        } catch (error: SecurityException) {
            Timber.d(error, "Cannot access Japanese recognition diagnostics")
        } finally {
            runCatching { temporary?.delete() }
        }
    }
}

/** Retired recognizers close after their last native task; subsequent work obtains a fresh client. */
internal class BorrowedScriptClient<T>(private val dispose: (T) -> Unit, private val create: () -> T) {
    private class Slot<T>(val client: T, var users: Int = 0, var retired: Boolean = false)
    private var current: Slot<T>? = null

    suspend fun <R> withClient(work: suspend (T) -> R): R {
        val slot = synchronized(this) {
            (current ?: Slot(create()).also { current = it }).also { it.users++ }
        }
        try { return work(slot.client) }
        finally {
            val retire = synchronized(this) { --slot.users == 0 && slot.retired }
            if (retire) dispose(slot.client)
        }
    }

    fun close() {
        val slot = synchronized(this) {
            val item = current ?: return
            current = null
            item.retired = true
            item.takeIf { it.users == 0 }
        }
        if (slot != null) dispose(slot.client)
    }
}
