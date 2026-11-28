package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.Bubble
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import kotlin.math.abs

internal data class MangaOcrCropPlan(
    val sourceBubbleIndex: Int,
    val cropIndex: Int,
    val cropCount: Int,
    val bubble: Bubble,
)

internal object MangaOcrCropPlanner {
    const val MAX_TEXT_BANDS_PER_CROP = 6

    fun plan(
        bubbles: List<Bubble>,
        rects: List<IntRect>,
        imageWidth: Int,
        imageHeight: Int,
        padding: Int,
        splitByTextBandBubbleIndices: Set<Int> = emptySet(),
    ): List<MangaOcrCropPlan> {
        val plans = ArrayList<MangaOcrCropPlan>(bubbles.size)
        for ((index, bubble) in bubbles.withIndex()) {
            val limit = if (index in splitByTextBandBubbleIndices) 1 else MAX_TEXT_BANDS_PER_CROP
            if (bubble.memberIndices.size <= limit) {
                plans.add(MangaOcrCropPlan(index, 0, 1, bubble))
                continue
            }
            val ordered = bubble.memberIndices.filterTo(ArrayList()) { it in rects.indices }
            val chunks = split(ordered, rects, limit)
            if (chunks.size < 2) {
                plans.add(MangaOcrCropPlan(index, 0, 1, bubble))
                continue
            }
            for ((chunk, members) in chunks.withIndex()) {
                var l = Int.MAX_VALUE
                var t = Int.MAX_VALUE
                var r = Int.MIN_VALUE
                var b = Int.MIN_VALUE
                for (member in members) {
                    val rect = rects[member]
                    l = minOf(l, rect.left)
                    t = minOf(t, rect.top)
                    r = maxOf(r, rect.right)
                    b = maxOf(b, rect.bottom)
                }
                val pad = padding.coerceAtLeast(0)
                val crop = IntRect(
                    (l - pad).coerceAtLeast(0), (t - pad).coerceAtLeast(0),
                    (r + pad).coerceAtMost(imageWidth), (b + pad).coerceAtMost(imageHeight),
                )
                val content = IntRect(
                    l.coerceIn(0, imageWidth), t.coerceIn(0, imageHeight),
                    r.coerceIn(0, imageWidth), b.coerceIn(0, imageHeight),
                )
                plans.add(MangaOcrCropPlan(index, chunk, chunks.size, Bubble(crop, content, members)))
            }
        }
        return plans
    }

    private fun split(members: ArrayList<Int>, rects: List<IntRect>, limit: Int): List<List<Int>> {
        if (members.size <= limit) return emptyList()
        var direction = 0
        for (index in members) {
            val rect = rects[index]
            val width = rect.width.coerceAtLeast(1)
            val height = rect.height.coerceAtLeast(1)
            if (width >= 1.2f * height) direction++
            else if (height >= 1.2f * width) direction--
        }
        val horizontal = direction > 0
        fun center(rect: IntRect): Float =
            if (horizontal) (rect.top + rect.bottom) * .5f else (rect.left + rect.right) * .5f
        members.sortWith { a, b ->
            val first = rects[a]
            val second = rects[b]
            val order = if (horizontal) center(first).compareTo(center(second)) else center(second).compareTo(center(first))
            if (order != 0) order else if (horizontal) first.left.compareTo(second.left) else first.top.compareTo(second.top)
        }

        val chunks = ArrayList<List<Int>>()
        var chunk = ArrayList<Int>()
        var bandSize = 0
        var centerSum = 0.0
        var widest = Int.MIN_VALUE
        var bandCount = 0
        for (id in members) {
            val rect = rects[id]
            val midpoint = center(rect)
            val span = if (horizontal) rect.height else rect.width
            if (bandSize == 0 || abs(midpoint - centerSum / bandSize) > maxOf(widest, span) * .5) {
                if (bandCount == limit) {
                    chunks.add(chunk)
                    chunk = ArrayList()
                    bandCount = 0
                }
                bandCount++
                centerSum = 0.0
                bandSize = 0
                widest = Int.MIN_VALUE
            }
            chunk.add(id)
            centerSum += midpoint.toDouble()
            bandSize++
            widest = maxOf(widest, span)
        }
        chunks.add(chunk)
        return chunks
    }
}
