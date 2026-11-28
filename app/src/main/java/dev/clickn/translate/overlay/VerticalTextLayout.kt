package dev.clickn.translate.overlay

import dev.clickn.translate.ocr.TextOrientation

internal fun resolveOverlayBlockOrientation(
    pageOrientation: TextOrientation, blockOrientation: TextOrientation?, followRecognition: Boolean,
): TextOrientation = if (followRecognition && blockOrientation != null && blockOrientation != TextOrientation.UNKNOWN)
    blockOrientation else pageOrientation

private fun Char.isAsciiWordCharacter(): Boolean = this in 'a'..'z' || this in 'A'..'Z' || this in '0'..'9'

internal fun normalizeVerticalOverlayText(raw: String): String {
    if ('\n' !in raw && '\r' !in raw) return raw
    return buildString(raw.length) {
        for (line in raw.lineSequence()) {
            val part = line.trim()
            if (part.isEmpty()) continue
            if (lastOrNull()?.isAsciiWordCharacter() == true && part.first().isAsciiWordCharacter()) append(' ')
            append(part)
        }
    }
}

internal fun verticalTextReadableMinSizePx(
    originalTextSizePx: Float, minReadableTextSizePx: Float, minimumOriginalSizeRatio: Float = 0.86f,
): Float = minOf(originalTextSizePx, maxOf(minReadableTextSizePx, originalTextSizePx * minimumOriginalSizeRatio.coerceIn(0f, 1f)))
