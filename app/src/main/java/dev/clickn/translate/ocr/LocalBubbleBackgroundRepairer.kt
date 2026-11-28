package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import kotlin.math.roundToInt

internal object LocalBubbleBackgroundRepairer {
    data class Region(val modelBubbleIndex: Int, val memberBounds: List<IntRect>, val modelMask: InstanceMask) {
        init { require(memberBounds.isNotEmpty()) }
    }

    data class CropMetric(
        val modelBubbleIndex: Int,
        val bounds: IntRect,
        val erasePixels: Int,
        val repairedPixels: Int,
        val acceptedComponentCount: Int,
        val componentCount: Int,
        val completionPixels: Int = repairedPixels,
        val repairedCompletionPixels: Int = repairedPixels,
        val completionReliable: Boolean = true,
        val completionStrategy: AdaptiveTextEraseCompletionPolicy.Strategy =
            AdaptiveTextEraseCompletionPolicy.Strategy.OBSERVED_SUPPORT,
    ) {
        val workingPixels get() = bounds.width * bounds.height
        val fullyRepaired get() = completionReliable && repairedPixels > 0 && componentCount > 0 &&
            acceptedComponentCount == componentCount &&
            repairedCompletionPixels.toFloat() / completionPixels.coerceAtLeast(1) >= .98f
    }

    data class Result(
        val repairResult: MaskedBackgroundRepairer.Result,
        val crops: List<CropMetric>,
        val fullFramePixels: Int,
    ) {
        val cropCount get() = crops.size
        val totalWorkingPixels get() = crops.sumOf { it.workingPixels }
        val maximumCropPixels get() = crops.maxOfOrNull { it.workingPixels } ?: 0
        val workingPixelRatio get() = if (fullFramePixels == 0) 0f else totalWorkingPixels.toFloat() / fullFramePixels
    }

    internal fun fullyRepairedModelIndices(crops: List<CropMetric>): Set<Int> {
        val ids = linkedSetOf<Int>()
        for (crop in crops) if (crop.fullyRepaired) ids.add(crop.modelBubbleIndex)
        return ids
    }

    fun repair(
        width: Int,
        height: Int,
        sourceArgb: IntArray,
        eraseMask: BooleanArray,
        regions: List<Region>,
    ): Result {
        require(width > 0 && height > 0 && width.toLong() * height == sourceArgb.size.toLong())
        require(eraseMask.size == sourceArgb.size)
        val pixels = sourceArgb.copyOf()
        val repaired = BooleanArray(sourceArgb.size)
        val decisions = ArrayList<MaskedBackgroundRepairer.ComponentDecision>()
        val metrics = ArrayList<CropMetric>()
        val ordered = if (regions.size < 2) regions else regions.sortedBy { it.modelBubbleIndex }
        for (i in 1 until ordered.size) {
            require(ordered[i - 1].modelBubbleIndex != ordered[i].modelBubbleIndex) {
                "Each model bubble must have exactly one local repair region"
            }
        }
        for (region in ordered) {
            val crop = planCrop(width, height, region.memberBounds, region.modelMask) ?: continue
            if (!hasErasePixels(crop, region.modelMask, eraseMask, width)) continue
            val size = crop.width * crop.height
            val localErase = BooleanArray(size)
            val allowed = BooleanArray(size)
            val localColors = IntArray(size)
            var erased = 0
            for (y in crop.top until crop.bottom) {
                val row = (y - crop.top) * crop.width
                val source = y * width + crop.left
                val model = (y - region.modelMask.top) * region.modelMask.width + crop.left - region.modelMask.left
                sourceArgb.copyInto(localColors, row, source, source + crop.width)
                region.modelMask.pixels.copyInto(allowed, row, model, model + crop.width)
                for (x in 0 until crop.width) {
                    if (allowed[row + x] && eraseMask[source + x]) {
                        localErase[row + x] = true
                        erased++
                    }
                }
            }
            val semantic = localErase.copyOf()
            for (box in region.memberBounds) {
                val margin = (minOf(box.width, box.height) * .08f).roundToInt().coerceIn(2, 12)
                val left = maxOf(box.left - margin, crop.left)
                val right = minOf(box.right + margin, crop.right)
                for (y in maxOf(box.top - margin, crop.top) until minOf(box.bottom + margin, crop.bottom)) {
                    val row = (y - crop.top) * crop.width - crop.left
                    for (x in left until right) if (allowed[row + x]) semantic[row + x] = true
                }
            }
            val completion = AdaptiveTextEraseCompletionPolicy.refine(crop.width, crop.height, localColors,
                localErase, localErase, semantic)
            val patch = MaskedBackgroundRepairer.repair(crop.width, crop.height, localColors,
                localErase, allowed, completion.mask)
            var painted = 0
            var target = 0
            var paintedTarget = 0
            for (y in crop.top until crop.bottom) {
                var i = (y - crop.top) * crop.width
                for (x in crop.left until crop.right) {
                    val required = semantic[i]
                    if (required) target++
                    if (patch.repairedMask[i]) {
                        val pixel = y * width + x
                        if (!repaired[pixel]) pixels[pixel] = patch.pixels[i]
                        repaired[pixel] = true
                        painted++
                        if (required) paintedTarget++
                    }
                    i++
                }
            }
            for (decision in patch.decisions) decisions.add(decision.copy(componentIndex = decisions.size))
            metrics.add(CropMetric(region.modelBubbleIndex, crop, erased, painted, patch.acceptedComponentCount,
                patch.decisions.size, target, paintedTarget, completion.reliable, completion.strategy))
        }
        return Result(MaskedBackgroundRepairer.Result(pixels, repaired, decisions), metrics, pixels.size)
    }

    private fun hasErasePixels(crop: IntRect, model: InstanceMask, erase: BooleanArray, width: Int): Boolean {
        for (y in crop.top until crop.bottom) {
            val row = y * width
            val maskRow = (y - model.top) * model.width - model.left
            for (x in crop.left until crop.right) {
                if (erase[row + x] && model.pixels[maskRow + x]) return true
            }
        }
        return false
    }

    internal fun planCrop(imageWidth: Int, imageHeight: Int, memberBounds: List<IntRect>, modelMask: InstanceMask): IntRect? {
        require(imageWidth > 0 && imageHeight > 0)
        if (memberBounds.isEmpty()) return null
        var left = memberBounds[0].left
        var right = memberBounds[0].right
        var top = memberBounds[0].top
        var bottom = memberBounds[0].bottom
        for (i in 1 until memberBounds.size) {
            val box = memberBounds[i]
            left = minOf(left, box.left)
            right = maxOf(right, box.right)
            top = minOf(top, box.top)
            bottom = maxOf(bottom, box.bottom)
        }
        left = maxOf(0, modelMask.left, left - 12)
        top = maxOf(0, modelMask.top, top - 12)
        right = minOf(imageWidth, modelMask.right, right + 12)
        bottom = minOf(imageHeight, modelMask.bottom, bottom + 12)
        return if (left < right && top < bottom) IntRect(left, top, right, bottom) else null
    }
}
