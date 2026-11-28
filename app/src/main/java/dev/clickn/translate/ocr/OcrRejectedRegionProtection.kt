package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal fun IntRect.overlapsProtectedSource(regions: List<IntRect>): Boolean =
    regions.any { intersects(it) }

private fun IntRect.intersects(other: IntRect): Boolean =
    left < other.right && other.left < right && top < other.bottom && other.top < bottom

internal fun ShapeAwareBubblePatch.protectSourceRegions(regions: List<IntRect>): ShapeAwareBubblePatch {
    var output: IntArray? = null
    for (region in regions) {
        if (!bounds.intersects(region)) continue
        val dest = output ?: pixels.copyOf().also { output = it }
        val left = maxOf(bounds.left, region.left) - bounds.left
        val right = minOf(bounds.right, region.right) - bounds.left
        if (left >= right) continue
        val top = maxOf(bounds.top, region.top) - bounds.top
        val bottom = minOf(bounds.bottom, region.bottom) - bounds.top
        for (row in top until bottom) {
            val offset = row * bounds.width
            dest.fill(0, offset + left, offset + right)
        }
    }
    return output?.let { copy(pixels = it) } ?: this
}
