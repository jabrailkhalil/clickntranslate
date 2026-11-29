package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import dev.clickn.translate.ocr.DelayedTextEraseMaskBuilder.ConfirmedBlock
import dev.clickn.translate.ocr.ShapeAwareTextLayout.Orientation
import java.text.BreakIterator
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.ceil
import kotlin.math.floor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

internal fun reusableBackgroundPatches(shapeTranslationPatches: List<ShapeAwareBubblePatch>,
    modelBackgroundPatches: List<ShapeAwareBubblePatch>, textBackgroundPatches: List<ShapeAwareBubblePatch>): List<ShapeAwareBubblePatch> {
    val replaced = hashSetOf<Int>()
    for (patch in shapeTranslationPatches) if (patch.role == ShapeAwareBubblePatch.Role.SHAPE_TRANSLATION) {
        patch.modelBubbleIndex?.let(replaced::add)
    }
    return buildList {
        for (patch in modelBackgroundPatches) if (patch.modelBubbleIndex !in replaced) add(patch)
        addAll(textBackgroundPatches)
    }
}

@Singleton
class ShapeAwareBubbleSessionStore @Inject constructor() {
    internal val manager = MangaDelayedMaskDebugSessionManager()
}

internal class MangaDelayedMaskDebugSessionManager {
    data class Input(val width: Int, val height: Int, val sourceArgb: IntArray, val candidateTextMask: BooleanArray,
        val memberBounds: List<IntRect>, val modelGroups: List<BubbleModelRegrouper.Group>, val modelMasks: List<InstanceMask>,
        val modelMaskQualities: List<BubbleShapeMaskQuality> = List(modelMasks.size) { BubbleShapeMaskQuality.TRUSTED },
        val protectedSourceBounds: List<IntRect> = emptyList()) {
        init {
            require(width > 0 && height > 0 && width.toLong() * height == sourceArgb.size.toLong())
            require(candidateTextMask.size == sourceArgb.size && modelMaskQualities.size == modelMasks.size)
        }
    }
    data class Batch(internal val sessionId: Long, internal val input: Input, internal val blocks: List<ConfirmedBlock>,
        internal val textBlocks: List<TextBlock>, internal val coordinateScale: Float) {
        val blockCount get() = blocks.size
    }
    data class Prepared(internal val batch: Batch, internal val confirmedBlocks: List<ConfirmedBlock>,
        val result: DelayedTextEraseMaskBuilder.Result, val repairResult: MaskedBackgroundRepairer.Result,
        val localRepairResult: LocalBubbleBackgroundRepairer.Result, val repairDurationMs: Long,
        val textMaskResult: TextPixelMaskBuilder.Result, val textMaskDurationUs: Long,
        val textRepairResult: LocalTextBackgroundRepairer.Result, val textRepairCoreDurationUs: Long,
        val textRepairDurationMs: Long, val modelBackgroundPatches: List<ShapeAwareBubblePatch>,
        val textBackgroundPatches: List<ShapeAwareBubblePatch>) {
        val backgroundPatches get() = modelBackgroundPatches + textBackgroundPatches
        val blockIndices get() = confirmedBlocks.mapTo(linkedSetOf()) { it.blockIndex }
    }
    data class Dump(val result: DelayedTextEraseMaskBuilder.Result, val repairResult: MaskedBackgroundRepairer.Result,
        val localRepairResult: LocalBubbleBackgroundRepairer.Result, val repairDurationMs: Long,
        val textMaskResult: TextPixelMaskBuilder.Result, val textMaskDurationUs: Long,
        val textRepairResult: LocalTextBackgroundRepairer.Result, val textRepairCoreDurationUs: Long,
        val textRepairDurationMs: Long, val shapeLayoutDecisions: List<ShapeLayoutDecision>, val shapeLayoutDurationMs: Long,
        val shapeAwarePatches: List<ShapeAwareBubblePatch>, val modelBackgroundPatches: List<ShapeAwareBubblePatch>,
        val textBackgroundPatches: List<ShapeAwareBubblePatch>, val displayedPatchCount: Int, val translatedBlockCount: Int)
    data class ShapeLayoutDecision(val modelBubbleIndex: Int, val accepted: Boolean, val reason: String,
        val orientation: Orientation, val fontSizePx: Int, val runCount: Int, val textLength: Int)

    private val guard = Any()
    private var latestId = 0L
    private var pending: Input? = null

    fun publish(input: Input) {
        synchronized(guard) { latestId++; pending = input }
    }
    fun claim(imageWidth: Int, imageHeight: Int, coordinateScale: Float, blocks: List<TextBlock>): Batch? {
        if (blocks.isEmpty() || !coordinateScale.isFinite() || coordinateScale <= 0) return null
        val frame: Input
        val id: Long
        synchronized(guard) {
            frame = pending ?: return null
            pending = null
            id = latestId
        }
        if (frame.width != imageWidth || frame.height != imageHeight) return null
        fun min(c: Int) = floor(c * coordinateScale).toInt()
        fun max(c: Int) = ceil(c * coordinateScale).toInt()
        val inputs = blocks.toList()
        val selections = inputs.mapIndexed { index, block ->
            val box = block.boundingBox
            ConfirmedBlock(index, block.sourceBoxesOrBoundingBox().map { r -> IntRect(min(r.left), min(r.top), max(r.right), max(r.bottom)) },
                semanticBounds = IntRect(min(box.left), min(box.top), max(box.right), max(box.bottom)))
        }
        return Batch(id, frame, selections, inputs, coordinateScale)
    }

    private fun indicesByModel(result: DelayedTextEraseMaskBuilder.Result, include: Set<Int>? = null): Map<Int, Set<Int>> {
        val grouped = linkedMapOf<Int, MutableSet<Int>>()
        for (d in result.decisions) if (d.accepted && (include == null || d.blockIndex in include)) {
            for (model in d.modelBubbleIndices) grouped.getOrPut(model, ::linkedSetOf).add(d.blockIndex)
        }
        return grouped
    }
    private fun Input.regions(result: DelayedTextEraseMaskBuilder.Result, blocks: List<ConfirmedBlock>): List<LocalBubbleBackgroundRepairer.Region> {
        val owner = IntArray(memberBounds.size) { -1 }
        for (group in modelGroups) {
            val id = group.modelBubbleIndex ?: continue
            if (group.source == BubbleModelRegrouper.Source.MODEL) {
                for (member in group.memberIndices) if (member in owner.indices && owner[member] == -1) owner[member] = id
            }
        }
        val byId = blocks.associateBy { it.blockIndex }
        val children = linkedMapOf<Int, MutableSet<Int>>()
        val semantic = hashMapOf<Int, MutableList<IntRect>>()
        for (decision in result.decisions) if (decision.accepted) {
            for (member in decision.memberIndices) {
                val id = owner.getOrNull(member) ?: continue
                if (id >= 0) children.getOrPut(id, ::linkedSetOf).add(member)
            }
            val box = byId[decision.blockIndex]?.semanticBounds ?: continue
            for (id in decision.modelBubbleIndices) semantic.getOrPut(id, ::arrayListOf).add(box)
        }
        return children.mapNotNull { (id, members) ->
            if (modelMaskQualities.getOrNull(id) != BubbleShapeMaskQuality.TRUSTED) return@mapNotNull null
            val mask = modelMasks.getOrNull(id) ?: return@mapNotNull null
            val boxes = members.map(memberBounds::get) + semantic[id].orEmpty()
            LocalBubbleBackgroundRepairer.Region(id, boxes, mask)
        }
    }

    private fun InstanceMask.bounds() = IntRect(left, top, right, bottom)
    private fun Input.paintBackground(mask: InstanceMask, repair: MaskedBackgroundRepairer.Result) =
        ShapeAwareBubblePatchComposer.composeBackground(width, height, repair.pixels, repair.repairedMask, mask)

    suspend fun prepare(batch: Batch, blockIndices: Set<Int>): Prepared = withContext(Dispatchers.Default) {
        val input = batch.input
        val selected = batch.blocks.filter { it.blockIndex in blockIndices }
        val erase = DelayedTextEraseMaskBuilder.build(input.width, input.height, input.candidateTextMask, input.memberBounds,
            input.modelGroups, input.modelMasks, selected)
        val started = System.nanoTime()
        val local = LocalBubbleBackgroundRepairer.repair(input.width, input.height, input.sourceArgb, erase.mask, input.regions(erase, selected))
        val bubbleMs = (System.nanoTime() - started) / 1_000_000
        val repaired = LocalBubbleBackgroundRepairer.fullyRepairedModelIndices(local.crops)
        val paintedBlocks = hashSetOf<Int>()
        val modelPatches = indicesByModel(erase).mapNotNull { (model, blocks) ->
            if (model !in repaired || input.modelMaskQualities.getOrNull(model) != BubbleShapeMaskQuality.TRUSTED) return@mapNotNull null
            val mask = input.modelMasks.getOrNull(model) ?: return@mapNotNull null
            paintedBlocks.addAll(blocks)
            ShapeAwareBubblePatch(model, mask.bounds(), input.paintBackground(mask, local.repairResult), batch.coordinateScale,
                blocks.sorted(), ShapeAwareBubblePatch.Role.TEXT_BACKGROUND).protectSourceRegions(input.protectedSourceBounds)
        }
        val startText = System.nanoTime()
        val textMask = TextPixelMaskBuilder.build(input.width, input.height, input.candidateTextMask, selected.filter { it.blockIndex !in paintedBlocks })
        val finishMask = System.nanoTime()
        val textRepair = LocalTextBackgroundRepairer.repair(input.width, input.height, input.sourceArgb, textMask.masks, batch.coordinateScale)
        val finishRepair = System.nanoTime()
        val textPatches = textRepair.blocks.mapNotNull { b ->
            if (!b.displayable) return@mapNotNull null
            val pixels = b.patchPixels ?: return@mapNotNull null
            ShapeAwareBubblePatch(null, b.mask.bounds, pixels, batch.coordinateScale, listOf(b.blockIndex),
                ShapeAwareBubblePatch.Role.TEXT_BACKGROUND).protectSourceRegions(input.protectedSourceBounds)
        }
        Prepared(batch, selected, erase, local.repairResult, local, bubbleMs, textMask, (finishMask - startText) / 1000,
            textRepair, (finishRepair - finishMask) / 1000, (finishRepair - startText) / 1_000_000, modelPatches, textPatches)
    }

    private fun orientation(batch: Batch, indices: Set<Int>, preferred: TextOrientation, follow: Boolean): Orientation {
        val choices = if (follow) indices.mapNotNull { batch.textBlocks.getOrNull(it)?.layoutOrientation } else emptyList()
        val ltr = choices.count { it == TextOrientation.VERTICAL_LTR }
        val rtl = choices.count { it == TextOrientation.VERTICAL_RTL }
        val selected = if (ltr + rtl > choices.size / 2) {
            if (ltr > rtl) TextOrientation.VERTICAL_LTR else TextOrientation.VERTICAL_RTL
        } else choices.firstOrNull { it == TextOrientation.HORIZONTAL_LTR || it == TextOrientation.HORIZONTAL_RTL } ?: preferred
        return when (selected) {
            TextOrientation.VERTICAL_LTR -> Orientation.VERTICAL_LEFT_TO_RIGHT
            TextOrientation.VERTICAL_RTL -> Orientation.VERTICAL_RIGHT_TO_LEFT
            else -> Orientation.HORIZONTAL
        }
    }

    private fun textColor(input: Input, repair: MaskedBackgroundRepairer.Result, mask: InstanceMask): Int {
        var count = 0L
        var r = 0L
        var g = 0L
        var b = 0L
        for (y in maxOf(0, mask.top) until minOf(input.height, mask.bottom)) {
            for (x in maxOf(0, mask.left) until minOf(input.width, mask.right)) {
                val index = y * input.width + x
                if (!repair.repairedMask[index] || !mask.pixels[(y - mask.top) * mask.width + x - mask.left]) continue
                val rgb = repair.pixels[index]
                r += rgb ushr 16 and 255
                g += rgb ushr 8 and 255
                b += rgb and 255
                count++
            }
        }
        if (count == 0L) return Color.BLACK
        val light = ((r.toFloat() / count) * .2126f + (g.toFloat() / count) * .7152f + (b.toFloat() / count) * .0722f) / 255f
        return if (light >= .55f) Color.BLACK else Color.WHITE
    }

    private fun glyphBoundaries(text: String): IntArray {
        val iterator = BreakIterator.getCharacterInstance(Locale.ROOT)
        iterator.setText(text)
        val offsets = IntArray(text.length + 1)
        var end = iterator.first()
        var n = 0
        while (end != BreakIterator.DONE) {
            offsets[n++] = end
            end = iterator.next()
        }
        return offsets.copyOf(n)
    }

    private fun draw(background: IntArray, mask: InstanceMask, paint: Paint, layout: ShapeAwareTextLayout.Result): IntArray {
        val surface = Bitmap.createBitmap(mask.width, mask.height, Bitmap.Config.ARGB_8888)
        try {
            surface.setPixels(background, 0, mask.width, 0, 0, mask.width, mask.height)
            val canvas = Canvas(surface)
            val fm = paint.fontMetrics
            val lift = -(fm.ascent + fm.descent) / 2
            for (run in layout.runs) {
                val box = run.bounds
                val x = (box.right + box.left) * .5f
                if (layout.orientation == Orientation.HORIZONTAL) {
                    canvas.drawText(run.text, x, (box.top + box.bottom) * .5f + lift, paint)
                } else {
                    val offsets = glyphBoundaries(run.text)
                    val count = offsets.size - 1
                    if (count == 0) continue
                    val step = box.height.toFloat() / count
                    for (n in 0 until count) {
                        canvas.drawText(run.text, offsets[n], offsets[n + 1], x, box.top + step * (n + .5f) + lift, paint)
                    }
                }
            }
            return IntArray(background.size).also { surface.getPixels(it, 0, mask.width, 0, 0, mask.width, mask.height) }
        } finally {
            surface.recycle()
        }
    }

    suspend fun finish(prepared: Prepared, successfulBlockIndices: Set<Int>, translatedBlockTexts: Map<Int, String>,
        outputOrientation: TextOrientation, followBlockOrientations: Boolean,
        displayPatches: suspend (List<ShapeAwareBubblePatch>) -> Int): Dump = withContext(Dispatchers.Default) {
        val tick = System.nanoTime()
        val batch = prepared.batch
        val input = batch.input
        val localRepairResult = prepared.localRepairResult
        val good = LocalBubbleBackgroundRepairer.fullyRepairedModelIndices(localRepairResult.crops)
        val ambiguous = prepared.result.decisions.filter { it.accepted && it.modelBubbleIndices.size != 1 }.mapTo(hashSetOf()) { it.blockIndex }
        val report = arrayListOf<ShapeLayoutDecision>()
        val patches = arrayListOf<ShapeAwareBubblePatch>()
        val backgroundByModel = prepared.modelBackgroundPatches.associateBy { it.modelBubbleIndex }
        var brush: Paint? = null
        for ((model, blocks) in indicesByModel(prepared.result, successfulBlockIndices)) {
            val direction = orientation(batch, blocks, outputOrientation, followBlockOrientations)
            val ordered = blocks.sorted()
            val text = ordered.mapNotNull(translatedBlockTexts::get).map(String::trim).filter(String::isNotEmpty).joinToString(" ")
            val mask = input.modelMasks.getOrNull(model)
            val quality = input.modelMaskQualities.getOrNull(model) ?: BubbleShapeMaskQuality.REJECTED
            val failure = when {
                mask == null -> "MODEL_MASK_UNAVAILABLE"
                mask.bounds().overlapsProtectedSource(input.protectedSourceBounds) -> "REJECTED_OCR_SOURCE_PROTECTED"
                quality.shapePatchRejectionReason != null -> quality.shapePatchRejectionReason
                model !in good -> "BACKGROUND_REPAIR_UNAVAILABLE"
                text.isEmpty() -> "TRANSLATION_UNAVAILABLE"
                ordered.any { it in ambiguous } -> "AMBIGUOUS_BLOCK_MODEL_MAPPING"
                else -> null
            }
            fun skip(reason: String) { report.add(ShapeLayoutDecision(model, false, reason, direction, 0, 0, text.length)) }
            if (failure != null) { skip(failure); continue }
            requireNotNull(mask)
            val paint = brush ?: Paint(Paint.ANTI_ALIAS_FLAG or Paint.DITHER_FLAG).apply {
                textAlign = Paint.Align.CENTER
                style = Paint.Style.FILL
            }.also { brush = it }
            val largest = (.48f * minOf(mask.width, mask.height)).toInt().coerceIn(10, 96)
            val fit = ShapeAwareTextLayout.layout(mask.width, mask.height, mask.pixels, text, direction, 10, largest) { value, px ->
                paint.textSize = px.toFloat()
                paint.measureText(value)
            }
            if (!fit.accepted) { skip(fit.reason.name); continue }
            paint.textSize = fit.fontSizePx.toFloat()
            paint.color = textColor(input, prepared.repairResult, mask)
            val colors = backgroundByModel[model]?.pixels ?: input.paintBackground(mask, prepared.repairResult)
            patches.add(ShapeAwareBubblePatch(model, mask.bounds(), draw(colors, mask, paint, fit), batch.coordinateScale, ordered))
            report.add(ShapeLayoutDecision(model, true, fit.reason.name, direction, fit.fontSizePx, fit.runs.size, text.length))
        }
        val layoutMs = (System.nanoTime() - tick) / 1_000_000
        val backgrounds = reusableBackgroundPatches(patches, prepared.modelBackgroundPatches, prepared.textBackgroundPatches)
        val shown = displayPatches(patches + backgrounds)
        Dump(prepared.result, prepared.repairResult, localRepairResult, prepared.repairDurationMs, prepared.textMaskResult,
            prepared.textMaskDurationUs, prepared.textRepairResult, prepared.textRepairCoreDurationUs, prepared.textRepairDurationMs,
            report, layoutMs, patches, prepared.modelBackgroundPatches, prepared.textBackgroundPatches, shown, successfulBlockIndices.size)
    }

    suspend fun finish(batch: Batch, successfulBlockIndices: Set<Int>, translatedBlockTexts: Map<Int, String>,
        outputOrientation: TextOrientation, followBlockOrientations: Boolean,
        displayPatches: suspend (List<ShapeAwareBubblePatch>) -> Int): Dump =
        finish(prepare(batch, successfulBlockIndices), successfulBlockIndices, translatedBlockTexts,
            outputOrientation, followBlockOrientations, displayPatches)
}
