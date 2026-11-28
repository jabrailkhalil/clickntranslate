package dev.clickn.translate.ocr

import android.graphics.Rect
import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal object BubbleTextBlockRegrouper {
    fun regroup(blocks: List<TextBlock>, bubbleByBlock: List<Int?>): List<TextBlock> {
        require(blocks.size == bubbleByBlock.size)
        val groups = linkedMapOf<Int, MutableList<TextBlock>>()
        val result = ArrayList<TextBlock>()
        for (i in blocks.indices) {
            val bubble = bubbleByBlock[i] ?: continue
            groups.getOrPut(bubble) { ArrayList() }.add(blocks[i])
        }
        for ((id, members) in groups) result.add(merge(id, members))
        for (i in blocks.indices) {
            if (bubbleByBlock[i] != null) continue
            val block = blocks[i]
            result.add(if (block.sourceBoxes.isEmpty()) block.copy(sourceBoxes = block.sourceBoxesOrBoundingBox()) else block)
        }
        result.sortWith(compareBy({ it.boundingBox.top }, { it.boundingBox.left }))
        return result
    }

    private fun merge(id: Int, members: List<TextBlock>): TextBlock {
        val source = ArrayList<Rect>()
        var left = Int.MAX_VALUE
        var top = Int.MAX_VALUE
        var right = Int.MIN_VALUE
        var bottom = Int.MIN_VALUE
        var confidence = Float.POSITIVE_INFINITY
        for (member in members) {
            confidence = minOf(confidence, member.confidence)
            for (box in member.sourceBoxesOrBoundingBox()) {
                source.add(box)
                left = minOf(left, box.left)
                top = minOf(top, box.top)
                right = maxOf(right, box.right)
                bottom = maxOf(bottom, box.bottom)
            }
        }
        val vertical = inferSourceLayoutOrientation(
            source.map { IntRect(it.left, it.top, it.right, it.bottom) },
            IntRect(left, top, right, bottom), TextOrientation.HORIZONTAL_LTR,
        ) == TextOrientation.VERTICAL_RTL
        val order = if (vertical) {
            compareByDescending<TextBlock> { it.boundingBox.centerX() }.thenBy { it.boundingBox.top }
        } else {
            compareBy<TextBlock>({ it.boundingBox.top }, { it.boundingBox.left })
        }
        val reading = members.sortedWith(order)
        return reading.first().copy(
            text = reading.asSequence().map { it.text }.filter(String::isNotBlank).joinToString("\n"),
            boundingBox = Rect(left, top, right, bottom),
            confidence = confidence,
            layoutOrientation = if (vertical) TextOrientation.VERTICAL_RTL else TextOrientation.HORIZONTAL_LTR,
            sourceBoxes = source,
            bubbleGroupId = id,
        )
    }
}
