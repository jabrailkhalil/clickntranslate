package dev.clickn.translate.overlay

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import dev.clickn.translate.data.OverlayTextAlignment
import java.text.BreakIterator
import java.util.Locale
import kotlin.math.ceil

/** A vertical cell contains one user-perceived glyph, even when represented by several code points. */
internal class VerticalGlyphs(val text: String) {
    private val starts: IntArray
    init {
        val it = BreakIterator.getCharacterInstance(Locale.ROOT)
        it.setText(text)
        val points = IntArray(text.length + 1)
        var n = 0
        var regionalStart = 0
        var regionalEnd = 0
        fun boundaryInsideGlyph(offset: Int): Boolean {
            if (offset == 0 || offset == text.length) return false
            val next = text.codePointAt(offset)
            val previous = text.codePointBefore(offset)
            if (previous == 0x0d && next == 0x0a) return true
            if (previous == 0x200d || next == 0x200d || next in 0xfe00..0xfe0f ||
                next in 0xe0100..0xe01ef || next in 0x1f3fb..0x1f3ff) return true
            if (!isRegionalIndicator(previous) || !isRegionalIndicator(next)) return false
            // Regional indicators are all two UTF-16 units. Inspect each run once, including
            // on OS versions whose character iterator already skips some pair boundaries.
            if (offset >= regionalEnd) {
                regionalStart = offset
                while (regionalStart > 0 && isRegionalIndicator(text.codePointBefore(regionalStart))) regionalStart -= 2
                regionalEnd = offset
                while (regionalEnd < text.length && isRegionalIndicator(text.codePointAt(regionalEnd))) regionalEnd += 2
            }
            return (offset - regionalStart) % 4 == 2
        }
        var end = it.first()
        while (end != BreakIterator.DONE) {
            if (!boundaryInsideGlyph(end)) points[n++] = end
            end = it.next()
        }
        starts = points.copyOf(n)
    }
    val size get() = starts.size - 1
    fun start(i: Int) = starts[i]
    fun end(i: Int) = starts[i + 1]
    fun code(i: Int) = text.codePointAt(starts[i])

    /** Emoji, keycaps and font fallback symbols can have ink wider than a CJK em. */
    fun needsSymbolInkBounds(i: Int): Boolean {
        val cp = code(i)
        if (cp in 0x1f000..0x1faff || Character.getType(cp) == Character.OTHER_SYMBOL.toInt()) return true
        var at = start(i) + Character.charCount(cp)
        while (at < end(i)) {
            val next = text.codePointAt(at)
            if (next == 0xfe0f || next == 0x20e3) return true
            at += Character.charCount(next)
        }
        return false
    }

    private fun isRegionalIndicator(codePoint: Int): Boolean = codePoint in 0x1f1e6..0x1f1ff

    inline fun columns(capacity: Int, visit: (first: Int, end: Int) -> Unit) {
        var first = 0
        for (i in 0 until size) {
            if (code(i) == 10 || code(i) == 13) {
                visit(first, i)
                first = i + 1
            } else if (i - first == capacity) {
                visit(first, i)
                first = i
            }
        }
        visit(first, size)
    }
}

object VerticalTextDrawer {
    enum class GlyphKind { UPRIGHT, ROTATE_90_CW, PUNCT_TOP_RIGHT }
    fun classify(codePoint: Int): GlyphKind = when (codePoint) {
        0x3001, 0x3002, 0xff0c, 0xff0e -> GlyphKind.PUNCT_TOP_RIGHT
        in 0x21..0x7e, in 0x3008..0x3011, 0xff08, 0xff09, 0xff5b, 0xff5d, 0x2014, 0x2015, 0x2026, 0xff5e -> GlyphKind.ROTATE_90_CW
        else -> GlyphKind.UPRIGHT
    }
    fun lineHeight(paint: Paint): Float = paint.fontMetrics.run { (descent - ascent) * 1.05f }
    fun columnWidth(paint: Paint): Float = maxOf(paint.textSize, paint.measureText("国"))
    private fun advance(paint: Paint, spacing: Float) = lineHeight(paint) + paint.textSize * spacing.coerceIn(0f, .2f)
    private fun capacity(height: Float, step: Float): Int = if (height <= 0 || step <= 0) Int.MAX_VALUE else maxOf(1, (height / step).toInt())

    fun measure(text: String, paint: Paint, maxHeightPx: Int = 0, letterSpacingEm: Float = 0f, lineSpacingMultiplier: Float = 1f) =
        measure(VerticalGlyphs(text), paint, maxHeightPx, letterSpacingEm, lineSpacingMultiplier)

    internal fun measure(glyphs: VerticalGlyphs, paint: Paint, maxHeightPx: Int, letterSpacingEm: Float,
        lineSpacingMultiplier: Float): Pair<Int, Int> {
        if (glyphs.size == 0) return 0 to 0
        val step = advance(paint, letterSpacingEm)
        var lines = 0
        var longest = 0
        glyphs.columns(capacity(maxHeightPx.toFloat(), step)) { from, until -> lines++; longest = maxOf(longest, until - from) }
        val width = columnWidth(paint) * lineSpacingMultiplier.coerceIn(1f, 2f) * lines
        val height = if (maxHeightPx > 0 && lines > 1) maxHeightPx else ceil(step * longest).toInt()
        return maxOf(1, ceil(width).toInt()) to maxOf(1, height)
    }

    internal fun alignmentOffset(availableSize: Float, contentSize: Float, alignment: OverlayTextAlignment): Float {
        val gap = maxOf(0f, availableSize - contentSize)
        return when (alignment) { OverlayTextAlignment.START -> 0f; OverlayTextAlignment.CENTER -> gap / 2; OverlayTextAlignment.END -> gap }
    }

    // Color bitmap strikes can extend outside their advance. Fit the ink and the advance
    // together inside the existing cell, leaving the other rows and columns in place.
    private fun drawSymbol(canvas: Canvas, text: String, start: Int, end: Int, paint: Paint,
        ink: Rect, font: Paint.FontMetrics, advance: Float, center: Float, top: Float,
        cellWidth: Float, cellHeight: Float) {
        paint.getTextBounds(text, start, end, ink)
        val left = minOf(0f, ink.left.toFloat())
        val right = maxOf(advance, ink.right.toFloat())
        val upper = minOf(font.ascent, ink.top.toFloat())
        val lower = maxOf(font.descent, ink.bottom.toFloat())
        val glyphWidth = right - left
        val glyphHeight = lower - upper
        if (glyphWidth <= 0f || glyphHeight <= 0f) return

        // A bilinear sample from a color strike may touch a pixel beyond its integer bounds.
        val guard = minOf(2f, cellWidth * .08f, cellHeight * .08f)
        val scale = minOf(1f, (cellWidth - 2 * guard) / glyphWidth, (cellHeight - 2 * guard) / glyphHeight)
        val x = center - scale * (left + right) / 2
        val baseline = top + cellHeight / 2 - scale * (upper + lower) / 2
        val saved = canvas.save()
        try {
            canvas.translate(x, baseline)
            canvas.scale(scale, scale)
            canvas.drawText(text, start, end, 0f, 0f, paint)
        } finally { canvas.restoreToCount(saved) }
    }

    fun draw(canvas: Canvas, text: String, paint: Paint, boundsW: Float, boundsH: Float, leftToRight: Boolean = false,
        letterSpacingEm: Float = 0f, lineSpacingMultiplier: Float = 1f, alignment: OverlayTextAlignment = OverlayTextAlignment.START) =
        draw(canvas, VerticalGlyphs(text), paint, boundsW, boundsH, leftToRight, letterSpacingEm, lineSpacingMultiplier, alignment)

    internal fun draw(canvas: Canvas, glyphs: VerticalGlyphs, paint: Paint, boundsW: Float, boundsH: Float, leftToRight: Boolean,
        letterSpacingEm: Float, lineSpacingMultiplier: Float, alignment: OverlayTextAlignment) {
        if (glyphs.size == 0 || boundsW <= 0 || boundsH <= 0) return
        val step = advance(paint, letterSpacingEm)
        val width = columnWidth(paint) * lineSpacingMultiplier.coerceIn(1f, 2f)
        val fm = paint.fontMetrics
        var column = 0
        var symbolInk: Rect? = null
        glyphs.columns(capacity(boundsH, step)) { first, end ->
            val offset = width * (column++ + .5f)
            val center = if (leftToRight) offset else boundsW - offset
            if (center >= -width && center <= boundsW + width) {
                val top = alignmentOffset(boundsH, (end - first) * step, alignment)
                for (i in first until end) {
                    val start = glyphs.start(i)
                    val limit = glyphs.end(i)
                    val advance = paint.measureText(glyphs.text, start, limit)
                    val cellTop = top + (i - first) * step
                    if (glyphs.needsSymbolInkBounds(i)) {
                        val bounds = symbolInk ?: Rect().also { symbolInk = it }
                        drawSymbol(canvas, glyphs.text, start, limit, paint, bounds, fm, advance, center, cellTop, width, step)
                        continue
                    }
                    val x = center - advance / 2
                    val y = cellTop - fm.ascent
                    when (classify(glyphs.code(i))) {
                        GlyphKind.UPRIGHT -> canvas.drawText(glyphs.text, start, limit, x, y, paint)
                        GlyphKind.PUNCT_TOP_RIGHT -> canvas.drawText(glyphs.text, start, limit, x + width / 4, y - step / 3, paint)
                        GlyphKind.ROTATE_90_CW -> {
                            val pivotY = y - step / 4
                            val saved = canvas.save()
                            try {
                                canvas.rotate(90f, center, pivotY)
                                canvas.drawText(glyphs.text, start, limit, x, pivotY + fm.descent, paint)
                            } finally { canvas.restoreToCount(saved) }
                        }
                    }
                }
            }
        }
    }
}
