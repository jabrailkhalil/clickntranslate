package dev.clickn.translate.translate

import dev.clickn.translate.data.RenderMode

internal object PageTranslationPresentationTextPolicy {
    fun normalize(presentation: RenderMode, text: String): String =
        if (presentation == RenderMode.FLOATING_WINDOW) FloatingWindowSingleLineTextPolicy.normalize(text) else text

    fun normalizeHistory(presentation: RenderMode, frame: DialogueContextFrame?): DialogueContextFrame? {
        if (presentation != RenderMode.FLOATING_WINDOW || frame == null) return frame
        return frame.copy(items = frame.items.map { item ->
            item.copy(
                source = FloatingWindowSingleLineTextPolicy.normalize(item.source),
                translation = item.translation?.let(FloatingWindowSingleLineTextPolicy::normalize),
                reusableOutput = item.reusableOutput?.let(FloatingWindowSingleLineTextPolicy::normalize),
            )
        })
    }
}

internal object FloatingWindowSingleLineTextPolicy {
    private fun lineBreak(char: Char): Boolean = char == '\r' || char == '\n' || char == '\u0085' || char == '\u2028' || char == '\u2029'

    fun normalize(text: String): String {
        if (text.none(::lineBreak)) return text
        return buildString(text.length) {
            var start = 0
            for (end in 0..text.length) {
                if (end != text.length && !lineBreak(text[end])) continue
                val line = text.substring(start, end).trim()
                start = end + 1
                if (line.isEmpty()) continue
                if (isNotEmpty() && needsSpace(Character.codePointBefore(this, length), line.codePointAt(0))) append(' ')
                append(line)
            }
        }
    }

    private fun needsSpace(left: Int, right: Int): Boolean {
        if (!Character.isLetterOrDigit(right) || compactScript(right) || compactScript(left)) return false
        if (Character.isLetterOrDigit(left)) return true
        return when (Character.getType(left)) {
            Character.CONNECTOR_PUNCTUATION.toInt(), Character.DASH_PUNCTUATION.toInt(),
            Character.END_PUNCTUATION.toInt(), Character.FINAL_QUOTE_PUNCTUATION.toInt(),
            Character.OTHER_PUNCTUATION.toInt() -> true
            else -> false
        }
    }

    private fun compactScript(codePoint: Int): Boolean = when (Character.UnicodeScript.of(codePoint)) {
        Character.UnicodeScript.HAN, Character.UnicodeScript.HIRAGANA, Character.UnicodeScript.KATAKANA,
        Character.UnicodeScript.HANGUL -> true
        else -> false
    }
}
