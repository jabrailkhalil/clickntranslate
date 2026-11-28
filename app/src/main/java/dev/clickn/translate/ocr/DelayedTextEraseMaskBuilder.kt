package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import kotlin.math.roundToInt
import kotlin.math.sqrt

internal object DelayedTextEraseMaskBuilder {
    enum class Reason {
        ACCEPTED, NO_SOURCE_BOXES, MEMBER_UNMATCHED, MEMBER_AMBIGUOUS,
        MODEL_GROUP_UNAVAILABLE, MODEL_MASK_UNAVAILABLE, TEXT_CORE_EMPTY, MODEL_MASK_COVERAGE_LOW,
    }

    data class ConfirmedBlock(val blockIndex: Int, val sourceBoxes: List<IntRect>, val semanticBounds: IntRect? = null)

    data class Decision(
        val blockIndex: Int,
        val accepted: Boolean,
        val reason: Reason,
        val memberIndices: List<Int> = emptyList(),
        val modelBubbleIndices: List<Int> = emptyList(),
        val selectedCorePixels: Int = 0,
        val outputPixels: Int = 0,
        val minimumModelCoverage: Float = 0f,
    ) {
        val useLegacyFallback: Boolean get() = !accepted
    }

    data class Result(val mask: BooleanArray, val decisions: List<Decision>) {
        val acceptedBlockCount: Int get() = decisions.count { it.accepted }
        val fallbackBlockCount: Int get() = decisions.count { !it.accepted }
    }

    fun build(
        width: Int,
        height: Int,
        candidateTextMask: BooleanArray,
        memberBounds: List<IntRect>,
        modelGroups: List<BubbleModelRegrouper.Group>,
        modelMasks: List<InstanceMask>,
        confirmedBlocks: List<ConfirmedBlock>,
    ): Result {
        require(width > 0 && height > 0 && width.toLong() * height == candidateTextMask.size.toLong())
        val output = BooleanArray(candidateTextMask.size)
        if (confirmedBlocks.isEmpty()) return Result(output, emptyList())

        val modelByMember = arrayOfNulls<Int>(memberBounds.size)
        for (group in modelGroups) {
            if (group.source != BubbleModelRegrouper.Source.MODEL) continue
            val model = group.modelBubbleIndex ?: continue
            for (id in group.memberIndices) {
                if (id in modelByMember.indices && modelByMember[id] == null) modelByMember[id] = model
            }
        }
        val references = arrayOfNulls<List<Reference>>(confirmedBlocks.size)
        val decisions = arrayOfNulls<Decision>(confirmedBlocks.size)
        val requested = linkedMapOf<IntRect, Int>()
        val matches = HashMap<IntRect, Int>()
        for ((index, block) in confirmedBlocks.withIndex()) {
            val members = block.sourceBoxes.map { box -> matches.getOrPut(box) { matchMember(box, memberBounds) } }
            val invalid = members.firstOrNull { it < 0 }
            if (members.isEmpty() || invalid != null) {
                val reason = when {
                    members.isEmpty() -> Reason.NO_SOURCE_BOXES
                    invalid == AMBIGUOUS -> Reason.MEMBER_AMBIGUOUS
                    else -> Reason.MEMBER_UNMATCHED
                }
                decisions[index] = Decision(block.blockIndex, false, reason)
                continue
            }
            val uniqueMembers = members.distinct()
            val models = uniqueMembers.mapNotNull { modelByMember[it] }
            if (models.size != uniqueMembers.size) {
                decisions[index] = Decision(block.blockIndex, false, Reason.MODEL_GROUP_UNAVAILABLE, uniqueMembers)
                continue
            }
            val uniqueModels = models.distinct()
            if (uniqueModels.any { it !in modelMasks.indices }) {
                decisions[index] = Decision(block.blockIndex, false, Reason.MODEL_MASK_UNAVAILABLE, uniqueMembers, uniqueModels)
                continue
            }
            val refs = ArrayList<Reference>(members.size)
            for (position in members.indices) {
                val box = block.sourceBoxes[position]
                val clipped = IntRect(
                    box.left.coerceIn(0, width), box.top.coerceIn(0, height),
                    box.right.coerceIn(0, width), box.bottom.coerceIn(0, height),
                )
                if (clipped.width <= 0 || clipped.height <= 0) {
                    refs.add(Reference(UNMATCHED, members[position], modelByMember[members[position]]!!))
                    continue
                }
                val id = requested.getOrPut(clipped) { requested.size }
                refs.add(Reference(id, members[position], modelByMember[members[position]]!!))
            }
            if (decisions[index] == null) references[index] = refs
        }

        if (references.any { it != null }) {
            val sourceBoxes = requested.keys.toList()
            val components = TextInkComponents(width, candidateTextMask)
            val idsBySource = Array(sourceBoxes.size) { components.select(sourceBoxes[it], height) }
            for ((index, refs) in references.withIndex()) {
                if (refs != null) decisions[index] = paint(
                    confirmedBlocks[index].blockIndex, refs, sourceBoxes, idsBySource, components,
                    width, height, modelMasks, output,
                )
            }
        }
        return Result(output, decisions.map { checkNotNull(it) })
    }

    private const val UNMATCHED = -1
    private const val AMBIGUOUS = -2

    private fun matchMember(box: IntRect, members: List<IntRect>): Int {
        val area = box.width.toFloat() * box.height
        var best = UNMATCHED
        var high = 0f
        var next = 0f
        for ((index, member) in members.withIndex()) {
            val overlapWidth = minOf(box.right, member.right) - maxOf(box.left, member.left)
            val overlapHeight = minOf(box.bottom, member.bottom) - maxOf(box.top, member.top)
            if (overlapWidth <= 0 || overlapHeight <= 0) continue
            val overlap = overlapWidth.toFloat() * overlapHeight
            val score = overlap / minOf(area, member.width.toFloat() * member.height)
            if (score < 0.72f) continue
            if (score > high) {
                next = high
                high = score
                best = index
            } else if (score > next) {
                next = score
            }
        }
        return if (best != UNMATCHED && high - next < 0.08f) AMBIGUOUS else best
    }

    private data class Reference(val source: Int, val member: Int, val model: Int)

    private fun paint(
        index: Int, refs: List<Reference>, boxes: List<IntRect>, idsBySource: Array<IntArray>,
        components: TextInkComponents, width: Int, height: Int, masks: List<InstanceMask>, output: BooleanArray,
    ): Decision {
        val members = refs.map { it.member }.distinct()
        val models = refs.map { it.model }.distinct()
        val byModel = linkedMapOf<Int, MutableMap<Int, Int>>()
        var minimum = 1f
        for (ref in refs) {
            if (ref.source == UNMATCHED) return Decision(index, false, Reason.MEMBER_UNMATCHED, members, models)
            val model = masks[ref.model]
            val ids = idsBySource[ref.source]
            if (ids.isEmpty()) return Decision(index, false, Reason.TEXT_CORE_EMPTY, members, models)
            var hits = 0
            var pixels = 0
            val box = boxes[ref.source]
            val radius = (minOf(box.width, box.height) * .075f).roundToInt().coerceIn(1, 8)
            val group = byModel.getOrPut(ref.model) { linkedMapOf() }
            for (id in ids) {
                group.putIfAbsent(id, radius)
                pixels += components.size(id)
                components.forEach(id) { pos -> if (model.contains(pos % width, pos / width)) hits++ }
            }
            val coverage = hits.toFloat() / pixels
            minimum = minOf(minimum, coverage)
            if (coverage < .86f) return Decision(index, false, Reason.MODEL_MASK_COVERAGE_LOW, members, models, minimumModelCoverage = coverage)
        }
        var selected = 0
        var added = 0
        for ((model, selectedComponents) in byModel) {
            val mask = masks[model]
            for ((id, radius) in selectedComponents) {
                selected += components.size(id)
                components.forEach(id) { pos ->
                    val x = pos % width
                    val y = pos / width
                    for (dy in -radius..radius) {
                        val yy = y + dy
                        if (yy < 0 || yy >= height) continue
                        val extent = sqrt((radius * radius - dy * dy).toDouble()).toInt()
                        for (xx in maxOf(0, x - extent) until minOf(width, x + extent + 1)) {
                            val at = yy * width + xx
                            if (!output[at] && mask.contains(xx, yy)) {
                                output[at] = true
                                added++
                            }
                        }
                    }
                }
            }
        }
        return Decision(index, true, Reason.ACCEPTED, members, models, selected, added, minimum)
    }
}

/** The pixel list doubles as the breadth-first queue. A component is visited at most once per page. */
internal class TextInkComponents(private val width: Int, private val candidate: BooleanArray) {
    private val labels = IntArray(candidate.size)
    private var pixels = IntArray(minOf(candidate.size, 4096))
    private var count = 0
    private val offsets = arrayListOf(0)

    fun size(id: Int): Int = offsets[id] - offsets[id - 1]

    inline fun forEach(id: Int, consume: (Int) -> Unit) {
        for (i in offsets[id - 1] until offsets[id]) consume(pixels[i])
    }

    fun select(box: IntRect, height: Int): IntArray {
        val margin = (minOf(box.width, box.height) * .08f).roundToInt().coerceIn(1, 12)
        val maxArea = maxOf(64, (box.width.toFloat() * box.height * 1.5f).roundToInt())
        val left = (box.left - margin).coerceAtLeast(0)
        val right = (box.right + margin).coerceAtMost(width)
        val top = (box.top - margin).coerceAtLeast(0)
        val bottom = (box.bottom + margin).coerceAtMost(height)
        val ids = linkedSetOf<Int>()
        for (y in top until bottom) {
            val row = y * width
            for (at in row + left until row + right) {
                if (candidate[at]) {
                    val id = label(at)
                    if (size(id) <= maxArea) ids.add(id)
                }
            }
        }
        return ids.toIntArray()
    }

    private fun label(seed: Int): Int {
        if (labels[seed] != 0) return labels[seed]
        val id = offsets.size
        var cursor = count
        fun visit(pixel: Int) {
            if (!candidate[pixel] || labels[pixel] != 0) return
            if (count == pixels.size) pixels = pixels.copyOf(minOf(candidate.size, pixels.size * 2))
            pixels[count++] = pixel
            labels[pixel] = id
        }
        visit(seed)
        while (cursor < count) {
            val p = pixels[cursor++]
            val x = p % width
            if (x > 0) visit(p - 1)
            if (x + 1 < width) visit(p + 1)
            if (p >= width) visit(p - width)
            if (p < candidate.size - width) visit(p + width)
        }
        offsets.add(count)
        return id
    }
}
