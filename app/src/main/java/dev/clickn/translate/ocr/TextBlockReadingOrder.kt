package dev.clickn.translate.ocr

import android.graphics.Rect
import kotlin.math.abs
import kotlin.math.roundToInt

private enum class ReadingAxis { X, Y }
private fun Rect.start(axis: ReadingAxis) = if (axis == ReadingAxis.X) left else top
private fun Rect.end(axis: ReadingAxis) = if (axis == ReadingAxis.X) right else bottom
private fun Rect.span(axis: ReadingAxis) = end(axis).toLong() - start(axis)
private fun Rect.mid(axis: ReadingAxis) = (start(axis).toLong() + end(axis)) / 2
private fun ReadingAxis.other() = if (this == ReadingAxis.X) ReadingAxis.Y else ReadingAxis.X

internal fun resolveTextBlockReadingOrientation(blocks: List<TextBlock>, orientationHint: TextOrientation? = null): TextOrientation {
    if (orientationHint != null && orientationHint != TextOrientation.UNKNOWN) return orientationHint
    dominantLayoutOrientation(blocks.map { it.layoutOrientation })?.let { return it }
    var portrait = 0
    var landscape = 0
    for (block in blocks) {
        val rect = block.boundingBox
        val height = rect.span(ReadingAxis.Y)
        val width = rect.span(ReadingAxis.X)
        if (height > width * 1.3f) portrait++
        if (width > height * 1.3f) landscape++
    }
    return if (portrait > landscape && portrait * 2L >= blocks.size) TextOrientation.VERTICAL_RTL else TextOrientation.HORIZONTAL_LTR
}

internal fun sortTextBlocksForReading(blocks: List<TextBlock>, orientationHint: TextOrientation? = null): List<TextBlock> {
    if (blocks.size < 2) return blocks
    val direction = resolveTextBlockReadingOrientation(blocks, orientationHint)
    if (direction == TextOrientation.VERTICAL_RTL && blocks.any {
        it.regionGranularity == TextRegionGranularity.BUBBLE || it.regionGranularity == TextRegionGranularity.FREE_TEXT
    }) return splitMangaHorizontalBands(blocks).flatMap { orderLines(it, direction) }
    return orderLines(blocks, direction)
}

private fun orderLines(blocks: List<TextBlock>, direction: TextOrientation): List<TextBlock> {
    if (blocks.size < 2) return blocks
    val columns = direction == TextOrientation.VERTICAL_LTR || direction == TextOrientation.VERTICAL_RTL
    val axis = if (columns) ReadingAxis.X else ReadingAxis.Y
    val reverseColumns = direction == TextOrientation.VERTICAL_RTL
    val thickness = blocks.sumOf { it.boundingBox.span(axis).coerceAtLeast(1) }.toDouble() / blocks.size
    val tolerance = maxOf(8f, thickness.toFloat() * if (columns) .75f else .65f)
    val centerOrder = if (reverseColumns) compareByDescending<TextBlock> { it.boundingBox.mid(axis) }
        else compareBy { it.boundingBox.mid(axis) }
    val scan = blocks.sortedWith(centerOrder.thenBy { it.boundingBox.start(axis.other()) })
    val lanes = mutableListOf<MutableList<TextBlock>>()
    var lane = mutableListOf<TextBlock>()
    var sum = 0L
    for (block in scan) {
        val center = block.boundingBox.mid(axis)
        // Centers arrive monotonically. Once a lane is too far away it cannot accept a later block.
        if (lane.isEmpty() || abs((sum.toDouble() / lane.size).toFloat() - center) > tolerance) {
            lane = mutableListOf()
            lanes.add(lane)
            sum = 0L
        }
        lane.add(block)
        sum += center
    }
    val ordered = if (columns) lanes else lanes.sortedBy { line -> line.minOf { it.boundingBox.top } }
    return ordered.flatMap { line ->
        when {
            columns -> line.sortedBy { it.boundingBox.top }
            direction == TextOrientation.HORIZONTAL_RTL -> line.sortedByDescending { it.boundingBox.right }
            else -> line.sortedBy { it.boundingBox.left }
        }
    }
}

internal fun mangaHorizontalBandGapThresholdPx(blocks: List<TextBlock>): Int {
    val sizes = mutableListOf<Long>()
    fun measure(rect: Rect) { sizes.add(minOf(rect.span(ReadingAxis.X), rect.span(ReadingAxis.Y)).coerceAtLeast(1)) }
    for (block in blocks) {
        if (block.sourceBoxes.isEmpty()) measure(block.boundingBox) else block.sourceBoxes.forEach(::measure)
    }
    if (sizes.isEmpty()) return 1
    sizes.sort()
    // Half the median thickness. This also handles an even number of rectangles.
    return ((sizes[(sizes.size - 1) / 2] + sizes[sizes.size / 2]) * .25f).roundToInt().coerceAtLeast(1)
}

private fun strips(blocks: List<TextBlock>, axis: ReadingAxis, gap: Long): List<List<TextBlock>> {
    if (blocks.size < 2) return listOf(blocks)
    val ordered = blocks.sortedWith(compareBy({ it.boundingBox.start(axis) }, { it.boundingBox.start(axis.other()) }))
    val pieces = mutableListOf<List<TextBlock>>()
    var first = 0
    var extent = ordered[0].boundingBox.end(axis)
    for (i in 1 until ordered.size) {
        val rect = ordered[i].boundingBox
        if (rect.start(axis).toLong() - extent >= gap) {
            pieces.add(ordered.subList(first, i))
            first = i
            extent = rect.end(axis)
        } else extent = maxOf(extent, rect.end(axis))
    }
    pieces.add(ordered.subList(first, ordered.size))
    return pieces
}

internal fun splitMangaHorizontalBands(blocks: List<TextBlock>) =
    strips(blocks, ReadingAxis.Y, mangaHorizontalBandGapThresholdPx(blocks).toLong())

internal fun sortTextBlocksForMergedPage(blocks: List<TextBlock>, orientationHint: TextOrientation? = null): List<TextBlock> {
    if (blocks.size < 2) return blocks
    return when (val direction = resolveTextBlockReadingOrientation(blocks, orientationHint)) {
        TextOrientation.VERTICAL_LTR, TextOrientation.VERTICAL_RTL -> {
            val todo = ArrayDeque<List<TextBlock>>()
            todo.addLast(blocks)
            buildList {
                while (todo.isNotEmpty()) {
                    val section = todo.removeLast()
                    val gap = mangaHorizontalBandGapThresholdPx(section).toLong()
                    val tiers = strips(section, ReadingAxis.Y, gap)
                    val parts = if (tiers.size > 1) tiers else {
                        val cols = strips(section, ReadingAxis.X, gap)
                        if (direction == TextOrientation.VERTICAL_RTL) cols.asReversed() else cols
                    }
                    if (parts.size > 1) parts.asReversed().forEach(todo::addLast) else addAll(orderLines(section, direction))
                }
            }
        }
        TextOrientation.HORIZONTAL_LTR, TextOrientation.HORIZONTAL_RTL -> horizontalPage(blocks, direction)
        else -> orderLines(blocks, direction)
    }
}

private fun wrapped(blocks: List<TextBlock>): Boolean {
    val parents = mutableMapOf<Int, Pair<Int, Int>>()
    for (block in blocks) {
        if (block.regionGranularity == TextRegionGranularity.PARAGRAPH && block.sourceBoxes.size > 1 &&
            block.sourceBoxes.minOf { it.bottom } <= block.sourceBoxes.maxOf { it.top }) return true
        val id = block.parentRegionId ?: continue
        if (block.regionGranularity != TextRegionGranularity.LINE) continue
        val box = block.boundingBox
        val previous = parents[id]
        val latestTop = maxOf(previous?.first ?: box.top, box.top)
        val earliestBottom = minOf(previous?.second ?: box.bottom, box.bottom)
        if (previous != null && latestTop >= earliestBottom) return true
        parents[id] = latestTop to earliestBottom
    }
    return false
}

private fun horizontalPage(blocks: List<TextBlock>, direction: TextOrientation): List<TextBlock> {
    if (!wrapped(blocks)) return orderLines(blocks, direction)
    val gutter = mangaHorizontalBandGapThresholdPx(blocks) * 4L
    fun columns(section: List<TextBlock>): List<TextBlock>? {
        val cols = strips(section, ReadingAxis.X, gutter)
        if (cols.size < 2 || !cols.all(::wrapped)) return null
        val sharedTop = cols.maxOf { c -> c.minOf { it.boundingBox.top } }
        val sharedBottom = cols.minOf { c -> c.maxOf { it.boundingBox.bottom } }
        if (sharedTop >= sharedBottom) return null
        val parentColumn = mutableMapOf<Int, Int>()
        for ((index, col) in cols.withIndex()) for (block in col) {
            val id = block.parentRegionId ?: continue
            if (parentColumn.getOrPut(id) { index } != index) return null
        }
        val order = if (direction == TextOrientation.HORIZONTAL_RTL) cols.asReversed() else cols
        return order.flatMap { orderLines(it, direction) }
    }
    columns(blocks)?.let { return it }
    val tiers = strips(blocks, ReadingAxis.Y, gutter)
    if (tiers.size > 1) {
        val resolved = tiers.map(::columns)
        if (resolved.any { it != null }) return tiers.flatMapIndexed { i, tier -> resolved[i] ?: orderLines(tier, direction) }
    }
    return orderLines(blocks, direction)
}
