package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal fun shouldDropMangaOcrNoise(text: String, rect: IntRect, imgW: Int, imgH: Int): Boolean {
    var count = 0
    var onlyPunctuation = true
    var first = 0
    var offset = 0
    while (offset < text.length) {
        val cp = text.codePointAt(offset)
        offset += Character.charCount(cp)
        if (Character.isWhitespace(cp) || Character.isSpaceChar(cp)) continue
        if (++count > 3) return false
        if (count == 1) first = cp
        when (Character.getType(cp)) {
            Character.CONNECTOR_PUNCTUATION.toInt(), Character.DASH_PUNCTUATION.toInt(),
            Character.START_PUNCTUATION.toInt(), Character.END_PUNCTUATION.toInt(),
            Character.INITIAL_QUOTE_PUNCTUATION.toInt(), Character.FINAL_QUOTE_PUNCTUATION.toInt(),
            Character.OTHER_PUNCTUATION.toInt() -> Unit
            else -> onlyPunctuation = false
        }
        if (count > 1 && !onlyPunctuation) return false
    }
    if (count == 0) return false

    val imageWidth = imgW.coerceAtLeast(1)
    val imageHeight = imgH.coerceAtLeast(1)
    val imageShort = minOf(imageWidth, imageHeight)
    val width = rect.width.coerceAtLeast(0)
    val height = rect.height.coerceAtLeast(0)
    val short = minOf(width, height)
    val long = maxOf(width, height)
    val area = width.toLong() * height
    val screenArea = imageWidth.toLong() * imageHeight

    if (onlyPunctuation && short <= maxOf(24, imageShort / 64) && long <= maxOf(48, imageShort / 32) &&
        area <= screenArea / 2000) return true
    if (count != 1 || !possibleEdgeArtifact(first)) return false

    val margin = maxOf(12, imageShort / 64)
    val nearEdge = rect.left <= margin || rect.top <= margin ||
        rect.right >= imageWidth - margin || rect.bottom >= imageHeight - margin
    return nearEdge && ((short <= maxOf(64, imageShort / 18) && long <= maxOf(96, imageShort / 10)) ||
        area <= screenArea / 400)
}

private fun possibleEdgeArtifact(cp: Int): Boolean = when (cp) {
    in 0x3400..0x4DBF, in 0x4E00..0x9FFF, in 0xF900..0xFAFF,
    '-'.code, '|'.code, '—'.code, '―'.code, '…'.code, '、'.code, '。'.code,
    '・'.code, 'ー'.code, '｜'.code, '･'.code -> true
    else -> false
}
