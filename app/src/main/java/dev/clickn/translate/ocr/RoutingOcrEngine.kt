// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Rect
import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import android.os.SystemClock
import dev.clickn.translate.data.MergeStrength
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import dev.clickn.translate.util.RuntimePerformanceKeyPolicy
import dev.clickn.translate.util.RuntimePerformanceStage
import javax.inject.Inject
import javax.inject.Singleton
import timber.log.Timber

@Singleton
class RoutingOcrEngine @Inject constructor(
    private val mlKit: MlKitOcrEngine,
    private val baidu: BaiduOcrEngine,
    private val tencent: TencentOcrEngine,
    private val paddle: PaddleOcrEngine,
    private val paddleAiStudio: PaddleAiStudioOcrEngine,
    private val youdao: YoudaoOcrEngine,
    private val umi: UmiOcrEngine,
    private val luna: LunaOcrEngine,
    private val manga: MangaOcrEngine,
    private val settingsRepository: SettingsRepository,
    private val performanceDiagnostics: RuntimePerformanceDiagnostics,
    private val automatic: AutomaticOcrRecognizer,
    private val tesseract: TesseractOcrEngine,
    @ApplicationContext private val context: Context,
) : OcrEngine {

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) =
        recognizeWithSettings(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(
        bitmap: Bitmap,
        kind: OcrEngineKind,
        settings: Settings,
    ): List<TextBlock> = recognizeWithSettings(bitmap, kind, settings)

    suspend fun recognizeWithSettings(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val started = SystemClock.elapsedRealtime()
        val read = if (kind == OcrEngineKind.ML_KIT_AUTO) automatic.recognize(bitmap, settings, ::recognizeRaw)
            else AutomaticOcrResult(recognizeRaw(bitmap, kind, settings), manga = kind == OcrEngineKind.MANGA_OCR_JA)
        performanceDiagnostics.observe(RuntimePerformanceStage.OCR,
            RuntimePerformanceKeyPolicy.bitmap(kind.name, bitmap.width, bitmap.height),
            (SystemClock.elapsedRealtime() - started).coerceAtLeast(0L))
        if (settings.developerOptionsEnabled) logBoxes("source", read.blocks)
        if (!settings.mergeAdjacentBlocks || OcrMergePresentationPolicy.deferGeometricMerge(
                settings.renderMode, settings.mergeAdjacentBlocks, settings.mergeStrength)) return read.blocks
        val mergeMangaFreeText = read.manga
        val groups = PageGeometryMerge(settings.mergeStrength)
        val result = SemanticBoxMergePolicy.mergeEligibleRuns(read.blocks, { row ->
            SemanticBoxMergePolicy.isMergeEligible(row.regionGranularity, row.parentRegionId,
                mergeStandaloneFreeText = mergeMangaFreeText)
        }, groups::merge)
        if (settings.developerOptionsEnabled) logBoxes("merged", result)
        return result
    }

    private suspend fun recognizeRaw(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        if (kind == OcrEngineKind.TESSERACT_ARABIC) {
            require(OcrLanguageCapability.supports(settings.copy(ocrEngine = kind), settings.sourceLang)) {
                context.getString(R.string.settings_tesseract_language_scope)
            }
            try {
                return tesseract.recognize(bitmap, kind, settings)
            } catch (problem: TesseractModelException) {
                when (problem.failure) {
                    TesseractModelFailure.MISSING, TesseractModelFailure.INVALID ->
                        throw ModelNotReadyException(context.getString(R.string.settings_tesseract_models_missing))
                    else -> throw problem
                }
            }
        }
        return when (kind) {
            OcrEngineKind.PADDLE_ONNX -> paddle.recognize(bitmap, kind, settings)
            OcrEngineKind.PADDLE_AI_STUDIO -> paddleAiStudio.recognize(bitmap, kind, settings)
            OcrEngineKind.MANGA_OCR_JA -> manga.recognize(bitmap, kind, settings)
            OcrEngineKind.UMI_OCR -> umi.recognize(bitmap, kind, settings)
            OcrEngineKind.LUNA_OCR -> luna.recognize(bitmap, kind, settings)
            OcrEngineKind.YOUDAO -> youdao.recognize(bitmap, kind, settings)
            OcrEngineKind.BAIDU -> baidu.recognize(bitmap, kind, settings)
            OcrEngineKind.TENCENT -> tencent.recognize(bitmap, kind, settings)
            else -> mlKit.recognize(bitmap, kind, settings)
        }
    }

    private fun logBoxes(stage: String, blocks: List<TextBlock>) {
        blocks.forEachIndexed { index, block ->
            Timber.tag("OcrMerge").i("%s row %d %s %s", stage, index + 1, block.boundingBox.toShortString(),
                block.text.take(80).replace("\n", "\\n").replace("\r", "\\r"))
        }
    }

    override fun close() {
        // One provider failing to close does not leave the remaining native sessions live.
        for (engine in listOf(mlKit, baidu, tencent, paddle, youdao, umi, luna, manga, tesseract, paddleAiStudio)) {
            runCatching { engine.close() }.onFailure { Timber.w(it, "Could not close %s", engine.javaClass.simpleName) }
        }
    }
}

private fun Rect.geometry() = MergeDebugRect(left, top, right, bottom)
private fun Rect.bubbleRect() = IntRect(left, top, right, bottom)

private class PageGeometryMerge(strength: MergeStrength) {
    private data class Limits(val offset: Float, val along: Float, val across: Float, val overlap: Float, val scale: Float)
    private val limits = when (strength) {
        MergeStrength.CONSERVATIVE -> Limits(.35f, .8f, .5f, .5f, 1.4f)
        MergeStrength.AGGRESSIVE -> Limits(.7f, 1.8f, 1.3f, .15f, 2.5f)
        MergeStrength.STANDARD, MergeStrength.ALL -> Limits(.5f, 1.2f, .8f, .3f, 1.6f)
    }

    fun merge(rows: List<TextBlock>): List<TextBlock> {
        if (rows.isEmpty()) return rows
        val byIndex = rows.map { it.boundingBox.geometry() }
        val base = medianInt(byIndex.map { minOf(it.width, it.height) })
        val keep = punctuationTargets(rows, base).values.flatten().toHashSet()
        val src = rows.filterIndexed { index, row ->
            index in keep || !shouldDropPreDirectionOcrNoise(row.text, row.confidence, byIndex[index], base)
        }
        if (src.size < 2) return src
        val orientation = detectMergeOrientation(src.map { it.boundingBox.geometry() }).orientation
        val page = if (orientation == Orientation.VERTICAL) TextOrientation.VERTICAL_RTL else TextOrientation.HORIZONTAL_LTR
        val combined = if (orientation == Orientation.HORIZONTAL) horizontal(src) else vertical(src)
        return combined.map { block ->
            if (block.layoutOrientation != null && block.layoutOrientation != TextOrientation.UNKNOWN) block
            else block.copy(layoutOrientation = inferSourceLayoutOrientation(
                block.sourceBoxesOrBoundingBox().map { it.bubbleRect() }, block.boundingBox.bubbleRect(), page))
        }
    }

    private fun horizontal(src: List<TextBlock>): List<TextBlock> {
        val lines = groupHorizontalLineRects(src.map { it.boundingBox.geometry() }, src.map { it.bubbleGroupId },
            limits.offset, limits.along, limits.scale).map { packPageRows(it.map(src::get), " ") }
        return groupHorizontalParagraphRects(lines.map { it.boundingBox.geometry() }, lines.map { it.bubbleGroupId },
            limits.across, limits.overlap).map { packPageRows(it.map(lines::get), "\n") }
    }

    private class Column(first: TextBlock) {
        val parts = arrayListOf(first)
        val bubble = first.bubbleGroupId
        var bounds = first.boundingBox.geometry()
        var lines = first.text.lineSequence().count { it.isNotBlank() }
        fun include(other: Column) {
            bounds = unionGeometry(bounds, other.bounds)
            lines += other.lines
            parts.addAll(other.parts)
        }
    }

    private fun vertical(rows: List<TextBlock>): List<TextBlock> {
        val basis = verticalColumnMergeLimits(rows.map { it.boundingBox.geometry() }, limits.across)
        val joined = mergeVerticalTerminalPunctuation(rows, basis.baseColumnWidth)
        val visible = joined.filterNot { shouldDropVerticalOcrNoise(it.text, it.confidence, it.boundingBox.geometry(), basis.baseColumnWidth) }
            .ifEmpty { joined }
        val columns = ArrayList<Column>()
        for (row in visible.sortedWith(compareBy({ it.boundingBox.left }, { it.boundingBox.top }))) {
            val next = Column(row)
            val previous = columns.lastOrNull()
            if (previous != null && previous.bubble == next.bubble && sameColumn(previous.bounds, next.bounds)) previous.include(next)
            else columns.add(next)
        }

        if (columns.size >= 2) {
            val spacing = verticalColumnMergeLimits(columns.map { it.bounds }, limits.across)
            var groups: List<Column> = columns
            repeat(10) {
                val sorted = groups.sortedWith(compareByDescending<Column> { it.bounds.left }.thenBy { it.bounds.top })
                val rightmost = IntArray(sorted.size)
                var edge = Int.MIN_VALUE
                for (j in sorted.indices.reversed()) {
                    edge = maxOf(edge, sorted[j].bounds.right)
                    rightmost[j] = edge
                }
                val used = BooleanArray(sorted.size)
                val next = ArrayList<Column>()
                for ((i, current) in sorted.withIndex()) {
                    if (used[i]) continue
                    next.add(current)
                    for (j in i + 1 until sorted.size) {
                        if (current.bounds.left.toLong() - rightmost[j] > maxOf(spacing.maxHorizontalGap, spacing.baseColumnWidth * 1.8f)) break
                        val other = sorted[j]
                        if (used[j] || current.bubble != other.bubble) continue
                        val adjacent = verticalColumnAdjacencyDebug(current.bounds, other.bounds)
                        val reason = verticalColumnMergeRejectReason(adjacent, spacing, limits.overlap)
                        val canSpan = reason == "gap" && wideGapForLines(adjacent, spacing, current.lines, other.lines)
                        if (reason == null || canSpan) {
                            current.include(other)
                            used[j] = true
                        }
                    }
                }
                if (groups.size == next.size) return groups.map { packPageRows(it.parts, "\n") }
                groups = next
            }
            return groups.map { packPageRows(it.parts, "\n") }
        }
        return columns.map { packPageRows(it.parts, "\n") }
    }

    private fun sameColumn(a: MergeDebugRect, b: MergeDebugRect): Boolean {
        val upper = if (a.top <= b.top) a else b
        val lower = if (a.top <= b.top) b else a
        val width = (a.width.toLong() + b.width) / 2
        val advance = lower.top.toLong() - upper.bottom
        return maxOf(a.width, b.width).toFloat() / minOf(a.width, b.width) <= limits.scale &&
            kotlin.math.abs(a.left.toLong() - b.left) < width * limits.offset &&
            advance >= -5 && advance <= width * limits.along
    }
}

private fun unionGeometry(a: MergeDebugRect, b: MergeDebugRect) = MergeDebugRect(
    minOf(a.left, b.left), minOf(a.top, b.top), maxOf(a.right, b.right), maxOf(a.bottom, b.bottom))

private fun packPageRows(rows: List<TextBlock>, delimiter: String): TextBlock {
    val first = rows.first()
    if (rows.size == 1) return first
    val text = StringBuilder()
    var bounds = first.boundingBox.geometry()
    val sources = ArrayList<Rect>()
    for (row in rows) {
        if (row.text.isNotBlank()) {
            if (text.isNotEmpty()) text.append(delimiter)
            text.append(row.text)
        }
        bounds = unionGeometry(bounds, row.boundingBox.geometry())
        sources.addAll(row.sourceBoxesOrBoundingBox())
    }
    return first.copy(text = if (text.isEmpty()) rows.last().text else text.toString(),
        boundingBox = Rect(bounds.left, bounds.top, bounds.right, bounds.bottom), sourceBoxes = sources)
}

private fun punctuationTargets(rows: List<TextBlock>, base: Int): Map<Int, List<Int>> =
    verticalTerminalPunctuationAttachments(rows.map { VerticalTerminalPunctuationBlock(it.text, it.boundingBox.geometry(), it.confidence, it.bubbleGroupId) }, base)

private fun wideGapForLines(info: VerticalColumnAdjacencyDebug, sizes: VerticalColumnMergeLimits, first: Int, second: Int): Boolean =
    minOf(first, second) >= 4 && info.horizontalGap > sizes.maxHorizontalGap && info.horizontalGap <= sizes.baseColumnWidth * 1.8f &&
        info.overlapHeight >= maxOf(sizes.minOverlapHeight.toLong(), sizes.baseColumnWidth * 4L) && info.overlapRatio >= .85f

internal enum class Orientation { HORIZONTAL, VERTICAL }

internal data class MergeOrientationDecision(val orientation: Orientation, val reason: String, val portraitCount: Int,
    val landscapeCount: Int, val strongVerticalCount: Int, val total: Int, val portraitRatio: Float)

internal fun detectMergeOrientation(rects: List<MergeDebugRect>): MergeOrientationDecision {
    var tall = 0
    var wide = 0
    var columns = 0
    for (r in rects) {
        if (r.height > r.width * 1.3f) tall++
        if (r.width > r.height * 1.3f) wide++
        if (r.height > r.width * 5f) columns++
    }
    val share = if (rects.isEmpty()) 0f else tall.toFloat() / rects.size
    val verdict = when {
        rects.isEmpty() -> "empty"
        columns >= 3 -> "strongVertical"
        tall > wide && share >= .5f -> "portraitMajority"
        else -> "fallbackHorizontal"
    }
    val direction = if (verdict == "strongVertical" || verdict == "portraitMajority") Orientation.VERTICAL else Orientation.HORIZONTAL
    return MergeOrientationDecision(direction, verdict, tall, wide, columns, rects.size, share)
}

internal data class MergeDebugRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width: Int get() = (right.toLong() - left).coerceIn(1L, Int.MAX_VALUE.toLong()).toInt()
    val height: Int get() = (bottom.toLong() - top).coerceIn(1L, Int.MAX_VALUE.toLong()).toInt()
    fun toLogString() = "($left,$top,$right,$bottom)"
}

internal fun groupHorizontalParagraphRects(
    rects: List<MergeDebugRect>,
    bubbleGroupIds: List<Int?>,
    verticalGapRatio: Float,
    horizontalOverlapRatio: Float,
): List<List<Int>> {
    require(rects.size == bubbleGroupIds.size)
    val order = rects.indices.sortedWith(compareBy({ rects[it].top }, { rects[it].left }))
    val groups = mutableListOf<MutableList<Int>>()
    val byBubble = mutableMapOf<Int?, MutableList<MutableList<Int>>>()
    for (index in order) {
        val current = rects[index]
        val active = byBubble.getOrPut(bubbleGroupIds[index]) { mutableListOf() }
        val it = active.iterator()
        var joined = false
        while (it.hasNext()) {
            val chain = it.next()
            val tail = rects[chain.last()]
            // Subsequent rectangles start at the same Y or lower. A chain outside this upper
            // bound cannot accept any of them, even if their line height differs.
            val gap = current.top.toLong() - tail.bottom
            if (gap > tail.height.coerceAtLeast(1) * maxOf(0f, verticalGapRatio)) {
                it.remove()
                continue
            }
            if (horizontalParagraphRectsAdjacent(tail, current, true, verticalGapRatio, horizontalOverlapRatio)) {
                chain.add(index)
                joined = true
                break
            }
        }
        if (!joined) {
            val chain = mutableListOf(index)
            active.add(chain)
            groups.add(chain)
        }
    }
    return groups
}

private fun horizontalParagraphRectsAdjacent(first: MergeDebugRect, second: MergeDebugRect, sameBubbleBoundary: Boolean,
                                              verticalGapRatio: Float, horizontalOverlapRatio: Float): Boolean {
    val height = minOf(first.height, second.height)
    val centerAdvance = second.top.toLong() - first.top + second.bottom.toLong() - first.bottom
    val overlap = minOf(first.right, second.right).toLong() - maxOf(first.left, second.left)
    return sameBubbleBoundary && centerAdvance >= height * .5f && !(second.top.toLong() - first.bottom > height * verticalGapRatio) &&
        overlap > 0 && overlap.toFloat() / minOf(first.width, second.width) >= horizontalOverlapRatio
}

private const val MIN_OCR_CONFIDENCE = .45f

private fun Char.isCjk(): Boolean = code in 0x3400..0x9FFF || code in 0xF900..0xFAFF ||
    code in 0x3040..0x30FF || code in 0xAC00..0xD7AF

private inline fun noisyFragment(text: String, confidence: Float, asciiOnly: Boolean, tiny: () -> Boolean): Boolean {
    if (text.isBlank()) return true
    if (confidence >= MIN_OCR_CONFIDENCE) return false
    var count = 0
    for (c in text) {
        if (c.isWhitespace()) continue
        if (++count > 4 || c.isCjk() || (asciiOnly && c !in '!'..'~')) return false
    }
    return tiny()
}

internal fun shouldDropVerticalOcrNoise(text: String, confidence: Float, rect: MergeDebugRect, baseColumnWidth: Int): Boolean =
    noisyFragment(text, confidence, false) {
        val normal = baseColumnWidth.coerceAtLeast(1)
        rect.width <= normal * .75f && (rect.height <= normal * 1.25f ||
            rect.width.toLong() * rect.height <= normal.toLong() * normal * .8f)
    }

internal fun shouldDropPreDirectionOcrNoise(text: String, confidence: Float, rect: MergeDebugRect, baseShortSide: Int): Boolean =
    noisyFragment(text, confidence, true) {
        val normal = baseShortSide.coerceAtLeast(1)
        minOf(rect.width, rect.height) <= normal * .75f && rect.width.toLong() * rect.height <= normal.toLong() * normal * 1.2f
    }

internal data class VerticalTerminalPunctuationBlock(
    val text: String, val rect: MergeDebugRect, val confidence: Float = 1f, val bubbleId: Int? = null,
)

private fun VerticalTerminalPunctuationBlock.isStop(): Boolean {
    val mark = text.filterNot(Char::isWhitespace)
    if (mark.length == 1 && mark[0] in ".。．｡") return true
    return !(confidence >= MIN_OCR_CONFIDENCE) && (mark == "°" || mark == "7o" || (mark.length == 1 && mark[0] in '!'..'~'))
}

private fun VerticalTerminalPunctuationBlock.canTakeStop(): Boolean =
    rect.height >= rect.width * 2L && text.any(Char::isCjk) && text.count { !it.isWhitespace() } >= 4

internal fun verticalTerminalPunctuationAttachments(blocks: List<VerticalTerminalPunctuationBlock>, baseColumnWidth: Int): Map<Int, List<Int>> {
    if (blocks.size < 2) return emptyMap()
    val stops = ArrayList<Int>()
    val columns = HashMap<Int?, MutableList<Int>>()
    blocks.forEachIndexed { i, block ->
        if (block.isStop()) stops.add(i)
        else if (block.canTakeStop()) columns.getOrPut(block.bubbleId) { ArrayList() }.add(i)
    }
    if (stops.isEmpty() || columns.isEmpty()) return emptyMap()
    for (group in columns.values) group.sortBy { blocks[it].rect.bottom }
    val normal = baseColumnWidth.coerceAtLeast(1)
    val reach = normal * .6f
    val result = linkedMapOf<Int, MutableList<Int>>()
    for (i in stops) {
        val mark = blocks[i]
        val nearby = columns[mark.bubbleId] ?: continue
        val r = mark.rect
        if (minOf(r.width, r.height) > normal * .75f || r.width.toLong() * r.height > normal.toLong() * normal * 1.2f) continue
        val x = r.left.toLong() + r.width / 2
        val y = r.top.toLong() + r.height / 2
        // Only column ends inside this vertical band are eligible. At a distance tie the
        // lower original provider index wins, independent of the spatial index order.
        var lo = 0
        var hi = nearby.size
        while (lo < hi) {
            val m = (lo + hi).ushr(1)
            if (y - blocks[nearby[m]].rect.bottom > reach) lo = m + 1 else hi = m
        }
        var owner = -1
        var best = Long.MAX_VALUE
        for (position in lo until nearby.size) {
            val j = nearby[position]
            val column = blocks[j].rect
            if (column.bottom.toLong() - y > reach) break
            if (y - column.top < column.height * .65f) continue
            val separation = kotlin.math.abs(x - column.left - column.width / 2)
            if (separation > column.width * .4f) continue
            val distance = separation + kotlin.math.abs(y - column.bottom)
            if (distance < best || (distance == best && j < owner)) {
                best = distance
                owner = j
            }
        }
        if (owner >= 0) result.getOrPut(owner) { ArrayList() }.add(i)
    }
    return result
}

internal fun mergeVerticalTerminalPunctuation(blocks: List<TextBlock>, baseColumnWidth: Int): List<TextBlock> {
    val joining = punctuationTargets(blocks, baseColumnWidth)
    if (joining.isEmpty()) return blocks
    val subsumed = BooleanArray(blocks.size)
    joining.values.forEach { members -> members.forEach { subsumed[it] = true } }
    return buildList {
        blocks.forEachIndexed { i, row ->
            if (subsumed[i]) return@forEachIndexed
            val stops = joining[i]
            if (stops == null) add(row) else {
                val bounds = stops.fold(row.boundingBox.geometry()) { total, j -> unionGeometry(total, blocks[j].boundingBox.geometry()) }
                add(row.copy(text = mergeVerticalTerminalPunctuationText(row.text),
                    boundingBox = Rect(bounds.left, bounds.top, bounds.right, bounds.bottom),
                    sourceBoxes = buildList {
                        addAll(row.sourceBoxesOrBoundingBox())
                        for (stop in stops) addAll(blocks[stop].sourceBoxesOrBoundingBox())
                    }))
            }
        }
    }
}

internal fun mergeVerticalTerminalPunctuationText(text: String): String =
    if (text.lastOrNull { !it.isWhitespace() }?.let { it in "。．｡.！!？?°" } == true) text else text + "。"

internal data class VerticalColumnAdjacencyDebug(val rightColumn: MergeDebugRect, val leftColumn: MergeDebugRect,
    val columnWidth: Int, val horizontalGap: Int, val overlapHeight: Int, val overlapRatio: Float)
internal data class VerticalColumnMergeLimits(val baseColumnWidth: Int, val maxHorizontalGap: Float,
    val minOverlapHeight: Int, val gapSamples: List<Int>)

internal fun verticalColumnMergeLimits(rects: List<MergeDebugRect>, verticalGapRatio: Float): VerticalColumnMergeLimits {
    val tall = rects.filter { it.height >= 48 && it.height >= it.width * 2L }
    val sample = if (tall.size < 2) rects else tall
    val normal = medianInt(sample.map { it.width })
    val overlap = maxOf(16, (normal * .75f).toInt())
    val gaps = ArrayList<Int>()
    var previous: MergeDebugRect? = null
    for (r in sample.sortedByDescending { it.left }) {
        previous?.let {
            val distance = verticalColumnAdjacencyDebug(it, r)
            if (distance.horizontalGap >= 0 && distance.overlapHeight >= overlap) gaps.add(distance.horizontalGap)
        }
        previous = r
    }
    val byWidth = normal * verticalGapRatio
    val upper = if (gaps.size < 3) byWidth else minOf(byWidth, 3f * medianInt(gaps) + normal * .25f)
    return VerticalColumnMergeLimits(normal, maxOf(12f, upper), overlap, gaps)
}

internal fun verticalColumnMergeRejectReason(debug: VerticalColumnAdjacencyDebug, limits: VerticalColumnMergeLimits,
                                              horizontalOverlapRatio: Float): String? = when {
    debug.horizontalGap > limits.maxHorizontalGap -> "gap"
    debug.overlapHeight < limits.minOverlapHeight -> "overlapHeight"
    debug.overlapRatio < horizontalOverlapRatio -> "overlapRatio"
    else -> null
}

internal fun verticalColumnMergeAllowed(debug: VerticalColumnAdjacencyDebug, limits: VerticalColumnMergeLimits,
                                        horizontalOverlapRatio: Float): Boolean =
    verticalColumnMergeRejectReason(debug, limits, horizontalOverlapRatio) == null

internal fun wideVerticalParagraphGapAllowed(debug: VerticalColumnAdjacencyDebug, limits: VerticalColumnMergeLimits,
                                             rightText: String, leftText: String): Boolean =
    wideGapForLines(debug, limits, rightText.lineSequence().count { it.isNotBlank() }, leftText.lineSequence().count { it.isNotBlank() })

internal fun verticalColumnAdjacencyDebug(first: MergeDebugRect, second: MergeDebugRect): VerticalColumnAdjacencyDebug {
    val right = if (first.left >= second.left) first else second
    val left = if (first.left >= second.left) second else first
    val overlap = (minOf(first.bottom, second.bottom).toLong() - maxOf(first.top, second.top)).coerceIn(0, Int.MAX_VALUE.toLong()).toInt()
    val gap = (right.left.toLong() - left.right).coerceIn(Int.MIN_VALUE.toLong(), Int.MAX_VALUE.toLong()).toInt()
    return VerticalColumnAdjacencyDebug(right, left, minOf(right.width, left.width), gap, overlap,
        overlap.toFloat() / minOf(first.height, second.height))
}

private fun medianInt(values: List<Int>): Int =
    if (values.isEmpty()) 1 else values.toIntArray().apply { sort() }[values.size / 2]
