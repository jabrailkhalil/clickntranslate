package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.DelayedTextEraseMaskBuilder.ConfirmedBlock
import kotlin.math.roundToInt
import kotlin.math.sqrt

internal object TextPixelMaskBuilder {
    enum class Reason { ACCEPTED, NO_SOURCE_BOXES, TEXT_CORE_EMPTY }

    data class BlockMask(
        val blockIndex: Int,
        val bounds: IntRect,
        val pixels: BooleanArray,
        val selectedCorePixels: Int,
        val corePixels: BooleanArray = pixels,
        val supportPixels: BooleanArray = pixels,
        val semanticPixels: BooleanArray = supportPixels,
    ) {
        init {
            require(bounds.width > 0 && bounds.height > 0 && bounds.width.toLong() * bounds.height == pixels.size.toLong())
            require(corePixels.size == pixels.size && supportPixels.size == pixels.size && semanticPixels.size == pixels.size)
            require(selectedCorePixels > 0 && corePixels.count { it } == selectedCorePixels)
        }

        val outputPixels: Int get() = pixels.count { it }
    }

    data class Decision(
        val blockIndex: Int, val accepted: Boolean, val reason: Reason,
        val selectedCorePixels: Int = 0, val outputPixels: Int = 0,
    )

    data class Result(val masks: List<BlockMask>, val decisions: List<Decision>) {
        val acceptedBlockCount: Int get() = masks.size
        val fallbackBlockCount: Int get() = decisions.count { !it.accepted }
    }

    fun build(width: Int, height: Int, candidateTextMask: BooleanArray, confirmedBlocks: List<ConfirmedBlock>): Result {
        require(width > 0 && height > 0 && width.toLong() * height == candidateTextMask.size.toLong())
        val masks = ArrayList<BlockMask>()
        val decisions = ArrayList<Decision>(confirmedBlocks.size)
        if (confirmedBlocks.isEmpty()) return Result(masks, decisions)
        val components = TextInkComponents(width, candidateTextMask)
        for (block in confirmedBlocks) {
            val sources = block.sourceBoxes.mapNotNull { it.clip(width, height) }
            if (sources.isEmpty()) {
                decisions.add(Decision(block.blockIndex, false, Reason.NO_SOURCE_BOXES))
                continue
            }
            val semantic = block.semanticBounds?.clip(width, height)
            val mask = buildMask(width, height, block.blockIndex, sources, semantic, components)
            if (mask == null) {
                decisions.add(Decision(block.blockIndex, false, Reason.TEXT_CORE_EMPTY))
            } else {
                masks.add(mask)
                decisions.add(Decision(block.blockIndex, true, Reason.ACCEPTED, mask.selectedCorePixels, mask.outputPixels))
            }
        }
        return Result(masks, decisions)
    }

    private fun buildMask(
        width: Int, height: Int, index: Int, boxes: List<IntRect>, semantic: IntRect?, components: TextInkComponents,
    ): BlockMask? {
        val selected = linkedMapOf<Int, Int>()
        val supports = ArrayList<IntRect>(boxes.size)
        var union = boxes.first()
        val sides = IntArray(boxes.size)
        for ((position, box) in boxes.withIndex()) {
            union = union.union(box)
            val side = minOf(box.width, box.height)
            sides[position] = side
            val radius = (side * .075f).roundToInt().coerceIn(1, 8)
            for (id in components.select(box, height)) selected[id] = maxOf(selected[id] ?: 0, radius)
            supports.add(box.padded((side * .08f).roundToInt().coerceIn(1, 12), width, height))
        }
        sides.sort()
        val scale = sides[sides.size / 2]
        if (semantic != null) {
            for (id in components.select(semantic, height)) {
                if (id in selected) continue
                var left = Int.MAX_VALUE
                var top = Int.MAX_VALUE
                var right = Int.MIN_VALUE
                var bottom = Int.MIN_VALUE
                components.forEach(id) { at ->
                    val x = at % width
                    val y = at / width
                    left = minOf(left, x)
                    top = minOf(top, y)
                    right = maxOf(right, x + 1)
                    bottom = maxOf(bottom, y + 1)
                }
                if (left < semantic.left || right > semantic.right || top < semantic.top || bottom > semantic.bottom) continue
                selected[id] = (scale * .075f).roundToInt().coerceIn(1, 8)
                val margin = (minOf(right - left, bottom - top) * .08f).roundToInt().coerceIn(1, 12)
                supports.add(IntRect(left, top, right, bottom).padded(margin, width, height))
            }
        }
        if (selected.isEmpty()) return null
        val extent = semantic ?: union
        val crop = union.union(extent).padded((scale * .35f).roundToInt().coerceIn(8, 64), width, height)
        val area = crop.width * crop.height
        val core = BooleanArray(area)
        val pixels = BooleanArray(area)
        var count = 0
        for ((id, radius) in selected) {
            components.forEach(id) { at ->
                val x = at % width
                val y = at / width
                if (x in crop.left until crop.right && y in crop.top until crop.bottom) {
                    core[(y - crop.top) * crop.width + x - crop.left] = true
                    count++
                }
                val extents = disks[radius]
                for (dy in -radius..radius) {
                    val yy = y + dy
                    if (yy !in crop.top until crop.bottom) continue
                    val spread = extents[dy + radius]
                    val from = maxOf(crop.left, x - spread)
                    val to = minOf(crop.right, x + spread + 1)
                    if (from >= to) continue
                    val row = (yy - crop.top) * crop.width - crop.left
                    pixels.fill(true, row + from, row + to)
                }
            }
        }
        if (count == 0) return null
        val supportMask = BooleanArray(area)
        for (box in supports) fill(supportMask, crop, box)
        val semanticMask = BooleanArray(area)
        fill(semanticMask, crop, extent.padded((scale * .08f).roundToInt().coerceIn(2, 12), width, height))
        return BlockMask(index, crop, pixels, count, core, supportMask, semanticMask)
    }

    private val disks = Array(9) { r ->
        IntArray(2 * r + 1) { i -> sqrt((r * r - (i - r) * (i - r)).toDouble()).toInt() }
    }

    private fun fill(mask: BooleanArray, crop: IntRect, box: IntRect) {
        val l = maxOf(crop.left, box.left)
        val r = minOf(crop.right, box.right)
        if (l >= r) return
        for (y in maxOf(crop.top, box.top) until minOf(crop.bottom, box.bottom)) {
            val row = (y - crop.top) * crop.width - crop.left
            mask.fill(true, row + l, row + r)
        }
    }

    private fun IntRect.clip(w: Int, h: Int): IntRect? {
        val l = maxOf(0, left)
        val t = maxOf(0, top)
        val r = minOf(w, right)
        val b = minOf(h, bottom)
        if (l >= r || t >= b) return null
        return if (l == left && r == right && t == top && b == bottom) this else IntRect(l, t, r, b)
    }

    private fun IntRect.padded(pad: Int, w: Int, h: Int) =
        IntRect(maxOf(0, left - pad), maxOf(0, top - pad), minOf(w, right + pad), minOf(h, bottom + pad))

    private fun IntRect.union(other: IntRect) =
        IntRect(minOf(left, other.left), minOf(top, other.top), maxOf(right, other.right), maxOf(bottom, other.bottom))
}
