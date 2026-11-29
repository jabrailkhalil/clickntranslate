package dev.clickn.translate.ocr

import kotlin.math.abs

/** Stable left-to-right assignment. Only fragments in the same bubble can share a row. */
internal fun groupHorizontalLineRects(
    rects: List<MergeDebugRect>,
    bubbleGroupIds: List<Int?>,
    alignmentTolerance: Float,
    adjacentGapRatio: Float,
    heightRatioLimit: Float,
): List<List<Int>> {
    require(rects.size == bubbleGroupIds.size)
    val minimumCover = maxOf(.5f, 1f - alignmentTolerance)
    val rowsByBubble = mutableMapOf<Int?, MutableList<MutableList<Int>>>()
    val orderedRows = mutableListOf<List<Int>>()

    // A new fragment must align with the whole row, but one nearby neighbour is enough.
    fun rowDistance(row: List<Int>, box: MergeDebugRect): Int? {
        var nearest = Int.MAX_VALUE
        var connected = false
        for (index in row) {
            val previous = rects[index]
            val shortHeight = minOf(previous.height, box.height)
            val commonHeight = minOf(previous.bottom, box.bottom) - maxOf(previous.top, box.top)
            if (!(maxOf(previous.height, box.height) <= shortHeight * heightRatioLimit &&
                        commonHeight > shortHeight * minimumCover)) return null
            val padding = minOf(minOf(previous.width, box.width) * .25f, shortHeight * .5f)
            if (box.left - previous.right < -padding) return null
            val separation = box.left - minOf(previous.right, box.right)
            if (separation <= (previous.height + box.height) * .5f * adjacentGapRatio) connected = true
            val distance = abs((previous.top + previous.bottom) - (box.top + box.bottom))
            nearest = minOf(nearest, distance)
        }
        return nearest.takeIf { connected }
    }

    val readingOrder = compareBy<Int> { rects[it].left }.thenBy { rects[it].top }
    for (index in rects.indices.sortedWith(readingOrder)) {
        val candidates = rowsByBubble.getOrPut(bubbleGroupIds[index]) { mutableListOf() }
        var best: MutableList<Int>? = null
        var distance = Int.MAX_VALUE
        for (row in candidates) {
            val current = rowDistance(row, rects[index]) ?: continue
            if (best == null || current < distance) {
                best = row
                distance = current
            }
        }
        if (best == null) {
            val row = mutableListOf(index)
            candidates.add(row)
            orderedRows.add(row)
        } else {
            best.add(index)
        }
    }
    return orderedRows.sortedWith(compareBy<List<Int>> { row -> row.minOf { rects[it].top } }
        .thenBy { row -> rects[row.first()].left })
}
