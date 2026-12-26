package dev.clickn.translate.overlay

import android.annotation.SuppressLint
import android.graphics.Path
import android.graphics.Rect
import android.graphics.RectF
import android.widget.TextView
import dev.clickn.translate.util.TapGesture
import kotlin.math.ceil
import kotlin.math.floor

/** Observe the tap without consuming TextView selection, native long press or scrolling. */
@SuppressLint("ClickableViewAccessibility")
internal fun TextView.observeWordTaps(onTap: (Pair<FloatingEnglishWordHit, Rect>?) -> Unit) {
    val gesture = TapGesture(context)
    setOnTouchListener { _, event ->
        if (gesture.isTap(event) && !hasSelection()) onTap(wordAndAnchor(this, event.x, event.y))
        false
    }
}

private fun wordAndAnchor(textView: TextView, x: Float, y: Float): Pair<FloatingEnglishWordHit, Rect>? {
    val layout = textView.layout ?: return null
    if (x < textView.totalPaddingLeft || x >= textView.width - textView.totalPaddingRight ||
        y < textView.totalPaddingTop || y >= textView.height - textView.totalPaddingBottom) return null
    val horizontal = textView.totalPaddingLeft - textView.scrollX
    val vertical = textView.totalPaddingTop - textView.scrollY
    val lineY = y - vertical
    if (lineY < 0 || lineY >= layout.height) return null
    val line = layout.getLineForVertical(lineY.toInt())
    val touchX = x - horizontal
    val left = maxOf(layout.getLineLeft(line), textView.scrollX.toFloat())
    val right = minOf(layout.getLineRight(line), (textView.width - textView.totalPaddingRight - horizontal).toFloat())
    if (touchX < left || touchX >= right) return null

    // TextView returns the nearest insertion point, which may be after the letter.
    // Check both sides against the selected word's actual span on this line.
    val offset = textView.getOffsetForPosition(x, y)
    val start = layout.getLineStart(line)
    val end = layout.getLineVisibleEnd(line)
    for (index in offset downTo offset - 1) {
        if (index !in start until end) continue
        val hit = floatingEnglishWordAt(textView.text, index) ?: continue
        val selection = Path()
        layout.getSelectionPath(maxOf(start, hit.start), minOf(end, hit.end), selection)
        val bounds = RectF()
        @Suppress("DEPRECATION") // This is the Path bounds overload available through SDK 35.
        selection.computeBounds(bounds, true)
        // A selection ending at a soft wrap can extend into the line's empty margin.
        val wordLeft = maxOf(left, bounds.left)
        val wordRight = minOf(right, bounds.right)
        if (touchX < wordLeft || touchX >= wordRight) continue
        val origin = IntArray(2).also(textView::getLocationInWindow)
        val anchor = Rect(floor(wordLeft).toInt(), layout.getLineTop(line),
            ceil(wordRight).toInt(), layout.getLineBottom(line))
        anchor.offset(origin[0] + horizontal, origin[1] + vertical)
        return hit to anchor
    }
    return null
}
