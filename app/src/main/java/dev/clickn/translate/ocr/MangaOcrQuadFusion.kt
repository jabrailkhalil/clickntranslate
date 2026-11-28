package dev.clickn.translate.ocr

internal fun fuseMangaOcrQuads(
    base: List<DBPostprocessor.Quad>,
    tiled: List<DBPostprocessor.Quad>,
    anchorGuardGap: Int,
): List<DBPostprocessor.Quad> {
    val anchors = dedupePaddleQuads(base)
    val candidates = dedupePaddleQuads(tiled)
    if (anchors.isEmpty()) return candidates
    if (candidates.isEmpty()) return anchors

    val occupied = anchors.map { it.axisAlignedBounds() }
    val combined = ArrayList<DBPostprocessor.Quad>(anchors.size + candidates.size)
    combined.addAll(anchors)
    val gap = anchorGuardGap.coerceAtLeast(0).toLong()
    for (candidate in candidates) {
        val bounds = candidate.axisAlignedBounds()
        if (occupied.none { withinGap(it, bounds, gap) }) combined.add(candidate)
    }
    return if (combined.size == anchors.size) anchors else dedupePaddleQuads(combined)
}

internal fun paddleQuadsWithinAxisGap(first: DBPostprocessor.Quad, second: DBPostprocessor.Quad, gap: Int): Boolean =
    withinGap(first.axisAlignedBounds(), second.axisAlignedBounds(), gap.coerceAtLeast(0).toLong())

private fun withinGap(first: IntArray, second: IntArray, gap: Long): Boolean =
    first[0] <= second[2] + gap && second[0] <= first[2] + gap &&
        first[1] <= second[3] + gap && second[1] <= first[3] + gap
