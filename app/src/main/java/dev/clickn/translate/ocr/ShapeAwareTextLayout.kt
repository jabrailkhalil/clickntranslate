package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import java.text.BreakIterator
import java.util.Locale
import kotlin.math.ceil

internal object ShapeAwareTextLayout {
    enum class Orientation { HORIZONTAL, VERTICAL_RIGHT_TO_LEFT, VERTICAL_LEFT_TO_RIGHT }
    enum class Reason { FIT, EMPTY_TEXT, INVALID_MASK, MASK_TOO_SMALL, NO_FIT }
    data class Run(val text: String, val bounds: IntRect)
    data class Result(val accepted: Boolean, val reason: Reason, val orientation: Orientation, val fontSizePx: Int, val runs: List<Run>)
    fun interface TextMeasurer { fun measure(text: String, fontSizePx: Int): Float }

    private const val closing = "、。，．！？：；）］｝〉》」』】〕〗〙〛”’…ー,.!?:;)]}"
    private const val opening = "（［｛〈《「『【〔〖〘〚“‘([{"
    private val spaces = Regex("\\s+")

    internal fun respectsKinsoku(lines: List<String>): Boolean = lines.withIndex().all { (i, value) ->
        value.isNotEmpty() && value.last() !in opening && (i == 0 || value.first() !in closing)
    }

    fun layout(
        width: Int, height: Int, mask: BooleanArray, text: String, orientation: Orientation,
        minimumFontSizePx: Int, maximumFontSizePx: Int, textMeasurer: TextMeasurer,
    ): Result {
        require(width >= 0 && height >= 0 && width.toLong() * height == mask.size.toLong())
        require(minimumFontSizePx in 1..maximumFontSizePx)
        fun rejected(reason: Reason) = Result(false, reason, orientation, 0, emptyList())
        val normalized = text.trim().replace(spaces, " ")
        if (normalized.isEmpty()) return rejected(Reason.EMPTY_TEXT)
        if (mask.none { it }) return rejected(Reason.INVALID_MASK)
        if (minOf(width, height) < minimumFontSizePx) return rejected(Reason.MASK_TOO_SMALL)
        val horizontal = orientation == Orientation.HORIZONTAL
        val along = if (horizontal) width else height
        val across = if (horizontal) height else width
        val content = Paragraph(if (horizontal) normalized else normalized.replace(" ", ""))
        val bands = Bands(width, mask, horizontal, along, across)
        var low = minimumFontSizePx
        var high = minOf(maximumFontSizePx, maxOf(width, height))
        var best = rejected(Reason.NO_FIT)
        while (low <= high) {
            val font = low + (high - low) / 2
            val runs = arrange(bands, content, orientation, font, textMeasurer)
            if (runs == null) high = font - 1 else {
                best = Result(true, Reason.FIT, orientation, font, runs)
                low = font + 1
            }
        }
        return best
    }

    /** A cell records the number of consecutive mask pixels ending here across the writing direction. */
    private class Bands(width: Int, mask: BooleanArray, horizontal: Boolean, val along: Int, val across: Int) {
        private val depth = IntArray(mask.size)
        init {
            for (v in 0 until across) for (u in 0 until along) {
                val i = v * along + u
                val source = if (horizontal) i else u * width + v
                if (mask[source]) depth[i] = if (v == 0) 1 else depth[i - along] + 1
            }
        }

        /** The longest usable interval; ties go to the first interval in reading order. */
        fun interval(top: Int, thickness: Int, margin: Int): IntRange? {
            val offset = (top + thickness - 1) * along
            var best = 0
            var end = 0
            var contiguous = 0
            for (u in 0 until along) {
                contiguous = if (depth[offset + u] >= thickness) contiguous + 1 else 0
                if (contiguous > best) { best = contiguous; end = u + 1 }
            }
            return if (best > margin * 2) (end - best + margin) until (end - margin) else null
        }
    }

    private class Paragraph(val text: String) {
        val stops: IntArray
        init {
            val boundaries = BreakIterator.getCharacterInstance(Locale.ROOT)
            boundaries.setText(text)
            val positions = ArrayList<Int>()
            var offset = boundaries.first()
            while (offset != BreakIterator.DONE) {
                positions += offset
                offset = boundaries.next()
            }
            stops = positions.toIntArray()
        }
        val size get() = stops.lastIndex
        fun slice(start: Int, end: Int): String = text.substring(stops[start], stops[end])
        fun blank(i: Int): Boolean = text[stops[i]].isWhitespace()

        fun breakAt(i: Int): Boolean {
            if (i >= size || i == 0) return true
            val pos = stops[i]
            val before = text[pos - 1]
            val after = text[pos]
            if (before.isWhitespace()) return true
            if (before in opening || after in closing) return false
            fun asciiWord(ch: Char) = ch.code < 128 && (ch.isLetterOrDigit() || ch == '_')
            return !(asciiWord(before) && asciiWord(after))
        }
    }

    private fun arrange(bands: Bands, text: Paragraph, direction: Orientation, font: Int, measurer: TextMeasurer): List<Run>? {
        val horizontal = direction == Orientation.HORIZONTAL
        val stride = ceil(font * if (horizontal) 1.22f else 1.18f).toInt()
        val cell = ceil(font * 1.12f).toInt()
        val margin = ceil(font * 0.24f).toInt()
        val slots = HashMap<Int, IntRange?>()
        for (count in 1..bands.across / stride) {
            val first = (bands.across - count * stride) / 2
            val runs = ArrayList<Run>(count)
            var start = 0
            var possible = true
            for (n in 0 until count) {
                val index = if (direction == Orientation.VERTICAL_RIGHT_TO_LEFT) count - n - 1 else n
                val v = first + index * stride
                val interval = if (v in slots) slots[v] else bands.interval(v, stride, margin).also { slots[v] = it }
                if (interval == null) { possible = false; break }
                if (start >= text.size) continue
                val capacity = interval.last + 1 - interval.first
                var end: Int
                if (horizontal) {
                    var fit = start
                    while (fit < text.size && measurer.measure(text.slice(start, fit + 1).trimEnd(), font) <= capacity) fit++
                    if (fit == start) { possible = false; break }
                    end = fit
                    while (end > start + 1 && !text.breakAt(end)) end--
                } else {
                    val maximum = minOf(text.size, start + capacity / cell)
                    if (maximum <= start) { possible = false; break }
                    end = maximum
                    while (end > start && !text.breakAt(end)) end--
                    if (end == start) end = maximum
                }
                val value = text.slice(start, end).trim()
                if (value.isEmpty() || value.last() in opening || (runs.isNotEmpty() && value.first() in closing)) {
                    possible = false
                    break
                }
                val advance = if (horizontal) ceil(measurer.measure(value, font)).toInt().coerceIn(0, capacity) else (end - start) * cell
                val u = interval.first + (capacity - advance) / 2
                val rect = if (horizontal) IntRect(u, v, u + advance, v + stride) else IntRect(v, u, v + stride, u + advance)
                runs += Run(value, rect)
                start = end
                while (start < text.size && text.blank(start)) start++
            }
            if (possible && start == text.size) return runs
        }
        return null
    }
}
