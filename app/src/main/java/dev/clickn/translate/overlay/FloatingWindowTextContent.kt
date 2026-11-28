package dev.clickn.translate.overlay

import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import dev.clickn.translate.data.FloatingWindowContentMode

internal enum class FloatingWindowTextRole { SOURCE, TRANSLATION, SEPARATOR }

internal data class FloatingWindowTextSegment(val text: String, val role: FloatingWindowTextRole, val pairIndex: Int) {
    override fun toString(): String = "FloatingWindowTextSegment(role=$role, pairIndex=$pairIndex, characters=${text.length})"
}

private inline fun forEachPart(pairs: List<Pair<String, String>>, mode: FloatingWindowContentMode,
                               consume: (String, FloatingWindowTextRole, Int) -> Unit) {
    val showSource = mode == FloatingWindowContentMode.SRC_AND_DST
    pairs.forEachIndexed { index, pair ->
        if (index > 0) consume("\n\n", FloatingWindowTextRole.SEPARATOR, index - 1)
        if (showSource) consume("・${pair.first}\n", FloatingWindowTextRole.SOURCE, index)
        consume(pair.second, FloatingWindowTextRole.TRANSLATION, index)
    }
}

internal fun floatingWindowTextSegments(pairs: List<Pair<String, String>>, mode: FloatingWindowContentMode) =
    buildList { forEachPart(pairs, mode) { text, role, index -> add(FloatingWindowTextSegment(text, role, index)) } }

internal fun styledFloatingWindowText(pairs: List<Pair<String, String>>, mode: FloatingWindowContentMode,
                                     textSizeSp: Float, foregroundColor: Int, mutedColor: Int): CharSequence {
    val output = SpannableStringBuilder()
    val sourceScale = (textSizeSp - 1).coerceAtLeast(10f) / textSizeSp.coerceAtLeast(1f)
    forEachPart(pairs, mode) { value, role, _ ->
        if (value.isNotEmpty()) {
            val start = output.length
            output.append(value)
            val color = if (role == FloatingWindowTextRole.TRANSLATION) foregroundColor else mutedColor
            output.setSpan(ForegroundColorSpan(color), start, output.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (role == FloatingWindowTextRole.SOURCE) {
                output.setSpan(RelativeSizeSpan(sourceScale), start, output.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
        }
    }
    return output
}

internal fun floatingWindowTranslationIndexForSelection(pairs: List<Pair<String, String>>, mode: FloatingWindowContentMode,
                                                       selectionStart: Int, selectionEnd: Int): Int? {
    val first = minOf(selectionStart, selectionEnd)
    val end = maxOf(selectionStart, selectionEnd)
    if (first < 0 || first == end) return null
    val dual = mode == FloatingWindowContentMode.SRC_AND_DST
    var position = 0L
    for ((i, pair) in pairs.withIndex()) {
        if (i > 0) position += 2
        if (dual) position += pair.first.length.toLong() + 2
        if (first < position) return null
        position += pair.second.length
        if (end <= position) return i
        if (first < position) return null
    }
    return null
}

internal fun hasSelectableFloatingWindowContent(pairs: List<Pair<String, String>>, mode: FloatingWindowContentMode): Boolean {
    val dual = mode == FloatingWindowContentMode.SRC_AND_DST
    return pairs.any { isTranslationBlockTextActionable(it.second) || dual && isTranslationBlockTextActionable(it.first) }
}
