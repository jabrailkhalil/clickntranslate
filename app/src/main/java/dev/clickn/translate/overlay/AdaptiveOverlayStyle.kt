package dev.clickn.translate.overlay

import android.graphics.Bitmap
import android.graphics.Rect
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.sourceBoxesOrBoundingBox
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

enum class AdaptiveStyleFallbackReason { NONE, INVALID_REGION, TOO_FEW_SAMPLES, BUSY_BACKGROUND }
enum class AdaptiveTextSizeSource { SOURCE_BOX_MEDIAN, AREA_PER_GLYPH, SAFE_DEFAULT }

data class AdaptiveTextSizeEstimate(val source: AdaptiveTextSizeSource, val maxTextSizeSp: Float,
                                    val sourceLineMedianPx: Float?, val sourceGlyphCount: Int, val scaledDensity: Float)

data class AdaptiveOverlayStyle(val backgroundColor: Int, val foregroundColor: Int, val maxTextSizeSp: Float,
                                val textSizeEstimate: AdaptiveTextSizeEstimate, val confidence: Float,
                                val fallbackReason: AdaptiveStyleFallbackReason) {
    val usedFallback: Boolean get() = fallbackReason != AdaptiveStyleFallbackReason.NONE
}

internal data class AdaptiveStyleSample(val edgeColors: IntArray, val boxWidthPx: Int, val boxHeightPx: Int,
                                       val sourceGlyphCount: Int, val scaledDensity: Float,
                                       val sourceLineThicknessPx: IntArray = IntArray(0))
internal const val ADAPTIVE_MIN_TEXT_SIZE_SP = 4
internal const val ADAPTIVE_MAX_TEXT_SIZE_SP = 28

internal enum class AdaptiveTextLayoutPhase { PLACEHOLDER, STREAMING, FINAL }
internal fun resolveAdaptiveTextLayoutPhase(text: CharSequence) =
    if (text.length == 1 && text[0] == '…') AdaptiveTextLayoutPhase.PLACEHOLDER else AdaptiveTextLayoutPhase.FINAL
internal fun resolveInitialAdaptiveTextLayoutPhase(text: CharSequence, requestedPhase: AdaptiveTextLayoutPhase?) =
    requestedPhase ?: resolveAdaptiveTextLayoutPhase(text)
internal fun shouldFitAdaptiveFinalBounds(phase: AdaptiveTextLayoutPhase) = phase != AdaptiveTextLayoutPhase.PLACEHOLDER
internal fun shouldReportAdaptiveTextLayout(phase: AdaptiveTextLayoutPhase) = phase != AdaptiveTextLayoutPhase.STREAMING

internal enum class AdaptiveTextOverflowReason { ELLIPSIS, TEXT_END, HEIGHT, MAX_LINES }
internal data class AdaptiveTextSizeSearchResult(val sizePx: Int, val probes: Int, val nextSizeFits: Boolean?)
internal data class AdaptiveOverlaySize(val width: Int, val height: Int)
internal fun adaptiveOverlaySize(originalWidth: Int, originalHeight: Int) =
    AdaptiveOverlaySize(maxOf(1, originalWidth), maxOf(1, originalHeight))

internal fun adaptiveFallbackEraseRects(block: OverlayIntRect) = listOf(OverlayIntRect(0, 0, block.width, block.height))

internal fun adaptiveEraseRects(block: OverlayIntRect, sourceBoxes: List<OverlayIntRect>): List<OverlayIntRect> {
    if (sourceBoxes.isEmpty()) return adaptiveFallbackEraseRects(block)
    val mapped = ArrayList<OverlayIntRect>(sourceBoxes.size)
    fun edge(pixel: Int, origin: Int, margin: Int, limit: Int) =
        (pixel.toLong() - origin + margin).coerceIn(0L, limit.toLong()).toInt()
    for (source in sourceBoxes) {
        val pad = (min(source.width, source.height) * 0.06f).roundToInt().coerceIn(2, 8)
        val x = edge(source.left, block.left, -pad, block.width)
        val y = edge(source.top, block.top, -pad, block.height)
        val endX = edge(source.right, block.left, pad, block.width)
        val endY = edge(source.bottom, block.top, pad, block.height)
        if (endX > x && endY > y) mapped.add(OverlayIntRect(x, y, endX, endY))
    }
    return mapped.ifEmpty { adaptiveFallbackEraseRects(block) }
}

internal fun adaptiveAutoSizeMaxSp(maxTextSizeSp: Float, minTextSizeSp: Int = ADAPTIVE_MIN_TEXT_SIZE_SP,
                                  maxAllowedTextSizeSp: Int = ADAPTIVE_MAX_TEXT_SIZE_SP): Int? {
    if (maxTextSizeSp.isNaN() || maxAllowedTextSizeSp <= minTextSizeSp) return null
    return minOf(maxAllowedTextSizeSp, maxTextSizeSp.roundToInt()).takeIf { it > minTextSizeSp }
}

internal fun horizontalOverlayMaxLines(allowWrap: Boolean, adaptiveTextFitEnabled: Boolean,
                                      availableHeightPx: Int, estimatedLineHeightPx: Int) = when {
    !allowWrap -> 1
    adaptiveTextFitEnabled -> Int.MAX_VALUE
    else -> maxOf(1, availableHeightPx / maxOf(1, estimatedLineHeightPx))
}

private fun overflowFlags(textLength: Int, end: Int, measured: Int, available: Int,
                          lines: Int, limit: Int, ellipsis: Boolean): Int {
    var flags = if (ellipsis) 1 else 0
    if (textLength > maxOf(0, end)) flags = flags or 2
    if (measured > maxOf(0, available)) flags = flags or 4
    if (limit > 0 && lines > limit) flags = flags or 8
    return flags
}

internal fun adaptiveTextLayoutOverflowReasons(textLength: Int, visibleTextEnd: Int, layoutHeightPx: Int,
    contentHeightPx: Int, lineCount: Int, maxLines: Int, ellipsized: Boolean): Set<AdaptiveTextOverflowReason> {
    val flags = overflowFlags(textLength, visibleTextEnd, layoutHeightPx, contentHeightPx, lineCount, maxLines, ellipsized)
    if (flags == 0) return emptySet()
    return AdaptiveTextOverflowReason.entries.filterTo(LinkedHashSet()) { flags and (1 shl it.ordinal) != 0 }
}

internal fun adaptiveTextLayoutOverflow(textLength: Int, visibleTextEnd: Int, layoutHeightPx: Int,
    contentHeightPx: Int, lineCount: Int, maxLines: Int, ellipsized: Boolean) =
    overflowFlags(textLength, visibleTextEnd, layoutHeightPx, contentHeightPx, lineCount, maxLines, ellipsized) != 0

internal fun adaptiveLargestFittingTextSizePx(minSizePx: Int, maxSizePx: Int,
                                             fits: (Int) -> Boolean): AdaptiveTextSizeSearchResult {
    var low = maxOf(1, minSizePx).toLong()
    val ceiling = maxOf(low, maxSizePx.toLong())
    var high = ceiling
    var best = low.toInt()
    var firstRejection = Long.MAX_VALUE
    var probes = 0
    while (low <= high) {
        val probe = (low + high) / 2
        probes++
        if (fits(probe.toInt())) { best = probe.toInt(); low = probe + 1 }
        else { firstRejection = probe; high = probe - 1 }
    }
    val next = when {
        best.toLong() == ceiling -> null
        best + 1L == firstRejection -> false
        else -> { probes++; fits(best + 1) }
    }
    return AdaptiveTextSizeSearchResult(best, probes, next)
}

internal fun adaptiveHorizontalOverflowHeight(currentHeightPx: Int, contentHeightPx: Int, requiredContentHeightPx: Int,
                                             topPx: Int, screenHeightPx: Int, lowerBoundaryPx: Int, gapPx: Int): Int {
    val current = maxOf(1, currentHeightPx).toLong()
    val growth = maxOf(0L, requiredContentHeightPx.toLong() - contentHeightPx)
    val bottom = minOf(screenHeightPx.toLong(), lowerBoundaryPx.toLong() - maxOf(0, gapPx))
    val space = maxOf(current, bottom - maxOf(0, topPx))
    return minOf(current + growth, space).toInt()
}

internal object AdaptiveOverlayStylePolicy {
    private const val BLACK = -0x1000000
    private const val WHITE = -1
    private val linear = DoubleArray(256) { value ->
        val fraction = value / 255.0
        if (fraction <= 0.04045) fraction / 12.92 else Math.pow((fraction + 0.055) / 1.055, 2.4)
    }

    private fun lightness(rgb: Int): Double =
        0.2126 * linear[(rgb ushr 16) and 255] + 0.7152 * linear[(rgb ushr 8) and 255] + 0.0722 * linear[rgb and 255]

    internal fun contrastRatio(foreground: Int, background: Int): Double {
        val a = lightness(foreground)
        val b = lightness(background)
        return (maxOf(a, b) + 0.05) / (minOf(a, b) + 0.05)
    }

    private fun bin(color: Int) = ((color ushr 12) and 0xf00) or ((color ushr 8) and 0xf0) or ((color ushr 4) and 0xf)

    /** A normal 32×32 perimeter has at most 124 samples, often just one or two distinct colours. */
    private class Votes(samples: Int) {
        private val table = IntArray(if (samples >= 1024) 4096 else Integer.highestOneBit(maxOf(1, samples)) * 4)
        private val keys = if (table.size == 4096) null else IntArray(table.size)
        fun add(key: Int): Int {
            val slots = keys ?: return ++table[key]
            val mask = table.lastIndex
            var index = ((key * -1640531527) ushr (32 - Integer.numberOfTrailingZeros(table.size))) and mask
            while (table[index] != 0 && slots[index] != key) index = (index + 1) and mask
            slots[index] = key
            return ++table[index]
        }
    }

    fun resolve(sample: AdaptiveStyleSample): AdaptiveOverlayStyle {
        val size = estimateTextSize(sample.boxWidthPx, sample.boxHeightPx, sample.sourceGlyphCount,
            sample.scaledDensity, sample.sourceLineThicknessPx)
        fun fallback(reason: AdaptiveStyleFallbackReason) =
            AdaptiveOverlayStyle(BLACK, WHITE, size.maxTextSizeSp, size, 0f, reason)
        if (min(sample.boxWidthPx, sample.boxHeightPx) < 8) return fallback(AdaptiveStyleFallbackReason.INVALID_REGION)
        val colors = sample.edgeColors
        if (colors.size < 8) return fallback(AdaptiveStyleFallbackReason.TOO_FEW_SAMPLES)
        val votes = Votes(colors.size)
        var visible = 0
        var winner = 0
        var plurality = 0
        var light = 0.0
        for (color in colors) {
            if (color ushr 24 < 128) continue
            val key = bin(color)
            val count = votes.add(key)
            if (count > plurality) { winner = key; plurality = count }
            visible++
            light += lightness(color)
        }
        if (visible < 8) return fallback(AdaptiveStyleFallbackReason.TOO_FEW_SAMPLES)
        val mean = light / visible
        var squared = 0.0
        var red = 0L
        var green = 0L
        var blue = 0L
        for (color in colors) {
            if (color ushr 24 < 128) continue
            val delta = lightness(color) - mean
            squared += delta * delta
            if (bin(color) == winner) {
                red += (color ushr 16) and 255
                green += (color ushr 8) and 255
                blue += color and 255
            }
        }
        val background = BLACK or ((red / plurality).toInt() shl 16) or ((green / plurality).toInt() shl 8) or (blue / plurality).toInt()
        val contrast = lightness(background) + 0.05
        val foreground = if (1.05 / contrast >= contrast / 0.05) WHITE else BLACK
        val deviation = sqrt(squared / visible).toFloat()
        val confidence = (plurality.toFloat() / visible * 0.65f + (1f - (deviation / 0.35f).coerceIn(0f, 1f)) * 0.35f).coerceIn(0f, 1f)
        val reason = if (confidence < 0.38f) AdaptiveStyleFallbackReason.BUSY_BACKGROUND else AdaptiveStyleFallbackReason.NONE
        return AdaptiveOverlayStyle(background, foreground, size.maxTextSizeSp, size, confidence, reason)
    }

    internal fun estimateMaxTextSizeSp(widthPx: Int, heightPx: Int, sourceGlyphCount: Int, scaledDensity: Float,
                                      sourceLineThicknessPx: IntArray = IntArray(0)) =
        estimateTextSize(widthPx, heightPx, sourceGlyphCount, scaledDensity, sourceLineThicknessPx).maxTextSizeSp

    internal fun estimateTextSize(widthPx: Int, heightPx: Int, sourceGlyphCount: Int, scaledDensity: Float,
                                 sourceLineThicknessPx: IntArray = IntArray(0)): AdaptiveTextSizeEstimate {
        val count = maxOf(0, sourceGlyphCount)
        if (widthPx <= 0 || heightPx <= 0 || !scaledDensity.isFinite() || scaledDensity <= 0f) {
            return AdaptiveTextSizeEstimate(AdaptiveTextSizeSource.SAFE_DEFAULT, 14f, null, count, scaledDensity)
        }
        val valid = sourceLineThicknessPx.count { it > 0 }
        val median = when (valid) {
            0 -> null
            1 -> sourceLineThicknessPx.first { it > 0 }.toFloat()
            else -> {
                val copy = IntArray(valid)
                var i = 0
                for (thickness in sourceLineThicknessPx) if (thickness > 0) copy[i++] = thickness
                copy.sort()
                (copy[(valid - 1) / 2].toLong() + copy[valid / 2]) / 2f
            }
        }
        val pixels = median ?: minOf(sqrt(widthPx.toDouble() * heightPx / maxOf(1, count)).toFloat() * 1.05f,
            min(widthPx, heightPx) * 0.82f)
        val size = (pixels / scaledDensity).coerceIn(ADAPTIVE_MIN_TEXT_SIZE_SP.toFloat(), ADAPTIVE_MAX_TEXT_SIZE_SP.toFloat())
        val source = if (median == null) AdaptiveTextSizeSource.AREA_PER_GLYPH else AdaptiveTextSizeSource.SOURCE_BOX_MEDIAN
        return AdaptiveTextSizeEstimate(source, size, median, count, scaledDensity)
    }
}

internal object AdaptiveOverlayStyleAnalyzer {
    fun analyze(bitmap: Bitmap, blocks: List<TextBlock>, scaledDensity: Float): List<AdaptiveOverlayStyle> =
        blocks.map { block ->
            val box = block.boundingBox
            val lines = block.sourceBoxesOrBoundingBox()
            val thickness = IntArray(lines.size) { min(lines[it].width(), lines[it].height()).coerceAtLeast(0) }
            var glyphs = 0
            var i = 0
            while (i < block.text.length) {
                val cp = block.text.codePointAt(i)
                if (!Character.isWhitespace(cp) && !Character.isSpaceChar(cp)) glyphs++
                i += Character.charCount(cp)
            }
            AdaptiveOverlayStylePolicy.resolve(AdaptiveStyleSample(border(bitmap, box), maxOf(0, box.width()),
                maxOf(0, box.height()), glyphs, scaledDensity, thickness))
        }

    private fun border(bitmap: Bitmap, box: Rect): IntArray {
        if (bitmap.isRecycled) return IntArray(0)
        val left = maxOf(0, box.left)
        val top = maxOf(0, box.top)
        val right = minOf(box.right, bitmap.width)
        val bottom = minOf(box.bottom, bitmap.height)
        if (right <= left || bottom <= top) return IntArray(0)
        val width = right - left
        val height = bottom - top
        val columns = minOf(32, width)
        val rows = minOf(32, height)
        val perimeter = columns * rows - maxOf(0, columns - 2) * maxOf(0, rows - 2)
        val colors = IntArray(perimeter)
        var index = 0
        fun sampleAt(col: Int, row: Int) {
            val x = left + minOf(width - 1, ((col + 0.5f) * width / columns).toInt())
            val y = top + minOf(height - 1, ((row + 0.5f) * height / rows).toInt())
            colors[index++] = bitmap.getPixel(x, y)
        }
        for (row in 0 until rows) {
            if (row == 0 || row == rows - 1) {
                for (col in 0 until columns) sampleAt(col, row)
            } else {
                sampleAt(0, row)
                if (columns > 1) sampleAt(columns - 1, row)
            }
        }
        return colors
    }
}
