package dev.clickn.translate.capture

import dev.clickn.translate.data.LoopTextRegionMode

internal data class LoopTextRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val isValid get() = left < right && top < bottom
    val width get() = dimension(left, right)
    val height get() = dimension(top, bottom)

    fun union(other: LoopTextRect) = LoopTextRect(minOf(left, other.left), minOf(top, other.top),
        maxOf(right, other.right), maxOf(bottom, other.bottom))
}

private fun dimension(start: Int, end: Int) = (end.toLong() - start).coerceIn(0, Int.MAX_VALUE.toLong()).toInt()
private fun midpoint(start: Int, end: Int): Int = ((start.toLong() + end) / 2).toInt()

internal data class LoopTextRoiCandidate(val text: String, val rect: LoopTextRect)

internal object LoopTextRoiPolicy {
    fun containsCenter(roi: LoopTextRect, candidate: LoopTextRect): Boolean =
        midpoint(candidate.left, candidate.right) in roi.left until roi.right &&
            midpoint(candidate.top, candidate.bottom) in roi.top until roi.bottom

    fun select(candidates: List<LoopTextRoiCandidate>, imageWidth: Int, imageHeight: Int,
               mode: LoopTextRegionMode = LoopTextRegionMode.AUTO): LoopTextRect? {
        if (imageWidth <= 0 || imageHeight <= 0 || candidates.isEmpty()) return null
        val usable = BooleanArray(candidates.size)
        val usePosition = mode != LoopTextRegionMode.ANYWHERE
        var winner: LoopTextRect? = null
        var bestScore = Long.MIN_VALUE
        var bestBand = -1
        for ((index, candidate) in candidates.withIndex()) {
            val box = candidate.rect
            if (!box.isValid) continue
            var characters = 0
            var lines = 0
            var currentLineHasText = false
            for (ch in candidate.text) {
                if (ch == '\r' || ch == '\n') currentLineHasText = false
                else if (!ch.isWhitespace()) {
                    characters++
                    if (!currentLineHasText) lines++
                    currentLineHasText = true
                }
            }
            if (characters < 2) continue
            usable[index] = true
            val y = midpoint(box.top, box.bottom)
            val band = if (mode == LoopTextRegionMode.LOWER_SCREEN_FIRST && y >= imageHeight * .55f) 1 else 0
            if (mode != LoopTextRegionMode.AUTO && band == 0 && characters < 4) continue
            val textScore = characters * (if (usePosition) 100L else 10_000L) + lines * 1_000L + box.width
            val score = textScore + if (usePosition) y * 5_000L / imageHeight else 0
            if (band > bestBand || band == bestBand && score > bestScore) {
                bestBand = band
                bestScore = score
                winner = box
            }
        }
        val primary = winner ?: return null
        var left = primary.left
        var top = primary.top
        var right = primary.right
        var bottom = primary.bottom
        for ((index, candidate) in candidates.withIndex()) {
            if (!usable[index]) continue
            val rect = candidate.rect
            val shared = minOf(primary.right, rect.right).toLong() - maxOf(primary.left, rect.left)
            if (shared * 4 < minOf(primary.width, rect.width)) continue
            val gap = maxOf(primary.top.toLong() - rect.bottom, rect.top.toLong() - primary.bottom, 0L)
            if (gap > maxOf(primary.height, rect.height) * 2L) continue
            left = minOf(left, rect.left)
            top = minOf(top, rect.top)
            right = maxOf(right, rect.right)
            bottom = maxOf(bottom, rect.bottom)
        }
        val height = bottom.toLong() - top
        val padX = maxOf(imageWidth / 12L, (right.toLong() - left) / 4)
        val upper = top - maxOf(imageHeight / 10L, height)
        val lower = bottom + maxOf(imageHeight / 8L, height)
        val x = axis(left - padX, right + padX, (imageWidth * .55f).toInt(), imageWidth)
        val y = axis(upper, lower, (imageHeight * .2f).toInt(), imageHeight)
        return LoopTextRect(x.first, y.first, x.second, y.second)
    }

    private fun axis(start: Long, end: Long, minimum: Int, extent: Int): Pair<Int, Int> {
        val length = (end - start).coerceIn(minimum.toLong(), extent.toLong())
        val origin = ((start + end) / 2 - length / 2).coerceIn(0, extent - length)
        return origin.toInt() to (origin + length).toInt()
    }
}

internal object LoopRoiCoordinatePolicy {
    fun mapFromRoi(block: LoopTextRect, roi: LoopTextRect, upscale2x: Boolean): LoopTextRect {
        val divisor = if (upscale2x) 2 else 1
        fun screen(origin: Int, offset: Int) = (origin.toLong() + offset / divisor)
            .coerceIn(Int.MIN_VALUE.toLong(), Int.MAX_VALUE.toLong()).toInt()
        return LoopTextRect(screen(roi.left, block.left), screen(roi.top, block.top),
            screen(roi.left, block.right), screen(roi.top, block.bottom))
    }
}
