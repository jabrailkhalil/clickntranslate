package dev.clickn.translate.util

import java.text.BreakIterator
import java.util.Locale

/** Keep text cells and truncated strings consistent across Android and JVM Unicode versions. */
internal class GraphemeBreaks(private val text: String) {
    private val iterator = BreakIterator.getCharacterInstance(Locale.ROOT).also { it.setText(text) }
    private var regionalStart = 0
    private var regionalEnd = 0

    private fun boundaryInsideGlyph(offset: Int): Boolean {
        if (offset == 0 || offset == text.length) return false
        val next = text.codePointAt(offset)
        val previous = text.codePointBefore(offset)
        if (previous == 0x0d && next == 0x0a) return true
        if (previous == 0x200d || next == 0x200d || next in 0xfe00..0xfe0f ||
            next in 0xe0100..0xe01ef || next in 0x1f3fb..0x1f3ff) return true
        if (!isRegionalIndicator(previous) || !isRegionalIndicator(next)) return false
        // Regional indicators are all two UTF-16 units. Inspect each run once, including
        // on OS versions whose character iterator already skips some pair boundaries.
        if (offset < regionalStart || offset >= regionalEnd) {
            regionalStart = offset
            while (regionalStart > 0 && isRegionalIndicator(text.codePointBefore(regionalStart))) regionalStart -= 2
            regionalEnd = offset
            while (regionalEnd < text.length && isRegionalIndicator(text.codePointAt(regionalEnd))) regionalEnd += 2
        }
        return (offset - regionalStart) % 4 == 2
    }

    private fun isRegionalIndicator(codePoint: Int): Boolean = codePoint in 0x1f1e6..0x1f1ff

    fun boundaries(): IntArray {
        val points = IntArray(text.length + 1)
        var n = 0
        var end = iterator.first()
        while (end != BreakIterator.DONE) {
            if (!boundaryInsideGlyph(end)) points[n++] = end
            end = iterator.next()
        }
        return points.copyOf(n)
    }

    private fun atOrBefore(end: Int): Int {
        var offset = if (iterator.isBoundary(end)) end else iterator.preceding(end)
        while (offset > 0 && boundaryInsideGlyph(offset)) offset = iterator.preceding(offset)
        return offset.coerceAtLeast(0)
    }

    companion object {
        fun prefixEnd(text: String, limit: Int): Int {
            if (limit <= 0) return 0
            if (limit >= text.length) return text.length
            if (text[limit - 1] in ' '..'~' && text[limit] in ' '..'~') return limit
            // Include the first excluded code point to detect a cut through a cluster.
            // Avoid giving the platform iterator a potentially multi-megabyte log.
            val end = if (text[limit].isLowSurrogate() && text[limit - 1].isHighSurrogate()) limit - 1 else limit
            val probeEnd = end + Character.charCount(text.codePointAt(end))
            return GraphemeBreaks(text.substring(0, probeEnd)).atOrBefore(end)
        }
    }
}
