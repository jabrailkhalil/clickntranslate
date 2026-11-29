package dev.clickn.translate.ocr

import android.graphics.Rect
import kotlin.math.ceil

internal data class MlKitJapaneseShadowVariant(val rotationDegrees: Int, val blocks: List<TextBlock>)

internal data class MlKitJapaneseShadowVariantEvaluation(
    val rotationDegrees: Int,
    val retainedBlocks: List<TextBlock>,
    val nonVerticalBlocks: List<TextBlock>,
    val annotationBlocks: List<TextBlock>,
    val edgeFragmentBlocks: List<TextBlock>,
    val verticalCharacterRatio: Float,
    val completeness: Float,
    val confidence: Float,
    val score: Float,
    val accepted: Boolean,
)

internal data class MlKitJapaneseShadowSelection(
    val selected: MlKitJapaneseShadowVariantEvaluation?,
    val evaluations: List<MlKitJapaneseShadowVariantEvaluation>,
)
internal enum class MlKitJapaneseRotationFallback { STOP, CLOCKWISE, COUNTERCLOCKWISE }

internal object MlKitJapaneseRotationFallbackPolicy {
    fun next(selection: MlKitJapaneseShadowSelection): MlKitJapaneseRotationFallback {
        val attempts = selection.evaluations
        if (selection.selected != null || attempts.none { it.rotationDegrees == 0 })
            return MlKitJapaneseRotationFallback.STOP
        if (attempts.none { it.rotationDegrees == 90 }) return MlKitJapaneseRotationFallback.CLOCKWISE
        if (attempts.any { it.rotationDegrees == -90 }) return MlKitJapaneseRotationFallback.STOP
        val hasText = attempts.any { it.retainedBlocks.isNotEmpty() || it.nonVerticalBlocks.isNotEmpty() }
        val hasVertical = attempts.any { it.verticalCharacterRatio > 0f }
        return if (!hasText || hasVertical) MlKitJapaneseRotationFallback.COUNTERCLOCKWISE
        else MlKitJapaneseRotationFallback.STOP
    }
}

internal object MlKitJapaneseShadowSelectionPolicy {
    private class Sample(val block: TextBlock) {
        val box: Rect = block.boundingBox
        val width = box.right - box.left
        val height = box.bottom - box.top
        val letters = block.text.count { !it.isWhitespace() }
        val vertical = height >= maxOf(1, width) * 1.25f

        fun beside(other: Sample, maxGap: Float): Boolean {
            if (block === other.block || other.width < width / .90f) return false
            val yOverlap = maxOf(0, minOf(box.bottom, other.box.bottom) - maxOf(box.top, other.box.top))
            val shortHeight = maxOf(1, minOf(height, other.height))
            val gap = maxOf(0, box.left - other.box.right, other.box.left - box.right)
            return yOverlap.toFloat() / shortHeight >= .80f && gap <= maxGap
        }
    }

    fun select(variants: List<MlKitJapaneseShadowVariant>, evidenceGlyphCount: Int,
               cropWidth: Int, cropHeight: Int): MlKitJapaneseShadowSelection {
        require(evidenceGlyphCount > 0 && cropWidth > 0 && cropHeight > 0)
        val reports = variants.map { measure(it, evidenceGlyphCount, cropWidth) }
        val winner = reports.asSequence().filter { it.accepted }
            .maxWithOrNull(compareBy<MlKitJapaneseShadowVariantEvaluation> { it.score }.thenBy { it.rotationDegrees == 0 })
        return MlKitJapaneseShadowSelection(winner, reports)
    }

    private fun median(values: IntArray): Float {
        if (values.isEmpty()) return 0f
        values.sort()
        val mid = values.size / 2
        return if (values.size % 2 != 0) values[mid].toFloat() else (values[mid - 1] + values[mid]) / 2f
    }

    private fun measure(input: MlKitJapaneseShadowVariant, reference: Int, cropWidth: Int): MlKitJapaneseShadowVariantEvaluation {
        val horizontal = mutableListOf<TextBlock>()
        val upright = mutableListOf<Sample>()
        var totalLetters = 0
        var verticalLetters = 0
        for (block in input.blocks) {
            val sample = Sample(block)
            totalLetters += sample.letters
            if (sample.vertical) {
                upright.add(sample)
                verticalLetters += sample.letters
            } else horizontal.add(block)
        }
        val columnWidth = median(IntArray(upright.size) { maxOf(1, upright[it].width) })
        val columnHeight = median(IntArray(upright.size) { maxOf(1, upright[it].height) })
        val annotations = mutableListOf<TextBlock>()
        val edges = mutableListOf<TextBlock>()
        val kept = mutableListOf<TextBlock>()
        var keptLetters = 0
        var excludedLetters = 0
        var weight = 0
        var sumConfidence = 0f

        for (sample in upright) {
            val small = sample.width <= columnWidth * .90f && sample.height <= columnHeight * .65f
            val border = maxOf(0, minOf(sample.box.left, cropWidth - sample.box.right))
            when {
                small && upright.size > 1 && upright.any { sample.beside(it, columnWidth * .20f) } -> annotations.add(sample.block)
                small && border <= columnWidth * .65f -> edges.add(sample.block)
                else -> {
                    kept.add(sample.block)
                    keptLetters += sample.letters
                    val contribution = maxOf(1, sample.letters)
                    weight += contribution
                    sumConfidence += sample.block.confidence * contribution
                    continue
                }
            }
            excludedLetters += sample.letters
        }
        val expected = maxOf(1, reference - excludedLetters)
        val completeness = minOf(keptLetters, expected).toFloat() / maxOf(keptLetters, expected)
        val ratio = if (totalLetters == 0) 0f else verticalLetters.toFloat() / totalLetters
        val confidence = if (weight == 0) 0f else sumConfidence / weight
        val score = completeness * .55f + ratio * .30f + confidence * .15f -
            (if (input.rotationDegrees == 0) 0f else .004f)
        return MlKitJapaneseShadowVariantEvaluation(
            input.rotationDegrees, kept, horizontal, annotations, edges, ratio, completeness, confidence, score,
            kept.isNotEmpty() && ratio >= .45f && keptLetters >= maxOf(3, ceil(expected * .5f).toInt()),
        )
    }
}
