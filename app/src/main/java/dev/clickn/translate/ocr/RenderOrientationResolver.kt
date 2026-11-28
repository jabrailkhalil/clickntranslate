package dev.clickn.translate.ocr

private inline fun <T> vote(items: List<T>, direction: (T) -> TextOrientation?): TextOrientation? {
    if (items.isEmpty()) return null
    val counts = IntArray(TextOrientation.entries.size)
    for (item in items) {
        val value = direction(item)
        if (value != null && value != TextOrientation.UNKNOWN) counts[value.ordinal]++
    }
    var winner: TextOrientation? = null
    var high = 0
    // Keep the existing layout priority on ties (stacked, vertical, then horizontal).
    for (candidate in TextOrientation.entries) {
        val votes = counts[candidate.ordinal]
        if (votes > 0 && votes >= high) {
            high = votes
            winner = candidate
        }
    }
    return winner
}

internal fun dominantLayoutOrientation(orientations: List<TextOrientation?>): TextOrientation? =
    vote(orientations) { it }

internal fun orientationHintFromLayout(blocks: List<TextBlock>): OrientationResult? =
    vote(blocks) { it.layoutOrientation }?.let {
        OrientationResult(orientation = it, confidence = 0.85f, source = "ocr-merge-layout")
    }

internal fun resolveRenderOrientation(
    hint: TextOrientation?, blockOrientations: List<TextOrientation?>,
): TextOrientation {
    val layout = dominantLayoutOrientation(blockOrientations)
    return when (layout) {
        TextOrientation.VERTICAL_LTR, TextOrientation.VERTICAL_RTL -> layout
        else -> hint?.takeUnless { it == TextOrientation.UNKNOWN } ?: layout ?: TextOrientation.HORIZONTAL_LTR
    }
}
