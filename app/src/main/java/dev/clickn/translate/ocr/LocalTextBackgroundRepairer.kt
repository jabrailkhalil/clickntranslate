package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.MaskedBackgroundRepairer.ComponentDecision
import dev.clickn.translate.ocr.TextPixelMaskBuilder.BlockMask

internal object LocalTextBackgroundRepairer {
    data class Timing(
        val totalUs: Long = 0L,
        val cropCopyUs: Long = 0L,
        val coverageUs: Long = 0L,
        val completionRefineUs: Long = 0L,
        val backgroundRepairUs: Long = 0L,
        val backgroundSampleUs: Long = 0L,
        val foregroundCompleteUs: Long = 0L,
        val residualRepairUs: Long = 0L,
        val residualScanUs: Long = 0L,
        val patchBuildUs: Long = 0L,
        val otherUs: Long = 0L,
    ) {
        val measuredStageUs get() = cropCopyUs + coverageUs + completionRefineUs + backgroundRepairUs +
            backgroundSampleUs + foregroundCompleteUs + residualRepairUs + residualScanUs + patchBuildUs

        fun toLogString(): String = "total=$totalUs,cropCopy=$cropCopyUs,coverage=$coverageUs," +
            "completion=$completionRefineUs,background=$backgroundRepairUs,samples=$backgroundSampleUs," +
            "foreground=$foregroundCompleteUs,residualRepair=$residualRepairUs,residual=$residualScanUs," +
            "patch=$patchBuildUs,other=$otherUs"
    }

    data class RejectionDiagnostic(
        val blockIndex: Int,
        val componentIndex: Int,
        val reason: MaskedBackgroundRepairer.Reason,
        val erasePixels: Int,
        val boundarySamples: Int,
        val dominantInlierFraction: Float,
        val colorSpread: Float,
    )

    data class BlockRepair(
        val blockIndex: Int,
        val mask: BlockMask,
        val coverage: TextRepairSolidCoverage.Plan,
        val completion: AdaptiveTextEraseCompletionPolicy.Result,
        val repairedPixels: Int,
        val acceptedComponentCount: Int,
        val componentCount: Int,
        val patchPixels: IntArray?,
        val decisions: List<ComponentDecision>,
        val initialResidualPixels: Int,
        val residualRepairPixels: Int,
        val residualRepairAttempted: Boolean,
        val residualRepairPasses: Int,
        val residualPixels: Int,
        val repairedSemanticPixels: Int,
        val requiredErasePixels: Int,
        val repairedRequiredErasePixels: Int,
        val regionForegroundAddedPixels: Int,
        val regionForegroundReason: TextRegionForegroundRecovery.Reason,
    ) {
        val publishable get() = patchPixels != null && repairedPixels > 0 && acceptedComponentCount > 0
        val fullyRepaired get() = displayable
        val displayable get() = publishable && acceptedComponentCount == componentCount &&
            TextRepairPatchCoveragePolicy.canDisplay(repairedPixels, residualPixels, patchPixels != null,
                requiredCoveragePixels = requiredErasePixels, repairedRequiredCoveragePixels = repairedRequiredErasePixels)
    }

    data class Result(val blocks: List<BlockRepair>, val timing: Timing = Timing()) {
        val fullyRepairedBlockCount get() = blocks.count { it.fullyRepaired }
        val publishableBlockCount get() = blocks.count { it.publishable }
        val displayableBlockCount get() = blocks.count { it.displayable }
        val repairedPixelCount get() = blocks.sumOf { it.repairedPixels }
        val residualRepairBlockCount get() = blocks.count { it.residualRepairAttempted }
        val residualRepairPixelCount get() = blocks.sumOf { it.residualRepairPixels }
        val residualPixelCount get() = blocks.sumOf { it.residualPixels }
        val totalWorkingPixels get() = blocks.sumOf { it.mask.pixels.size }
    }

    fun rejectionDiagnostics(result: Result): List<RejectionDiagnostic> {
        val diagnostics = ArrayList<RejectionDiagnostic>()
        for (block in result.blocks) for (part in block.decisions) {
            if (!part.accepted) diagnostics.add(RejectionDiagnostic(block.blockIndex, part.componentIndex,
                part.reason, part.erasePixels, part.boundarySamples, part.dominantInlierFraction, part.colorSpread))
        }
        return diagnostics
    }

    private enum class Step { CROP, COVERAGE, COMPLETION, REPAIR, SAMPLES, FOREGROUND, RETRY, RESIDUAL, PATCH }

    private class Stopwatch {
        val elapsed = LongArray(Step.entries.size)
        val start = System.nanoTime()
        inline fun <T> measure(step: Step, work: () -> T): T {
            val before = System.nanoTime()
            val result = work()
            elapsed[step.ordinal] += System.nanoTime() - before
            return result
        }
        fun finish(): Timing {
            val total = (System.nanoTime() - start) / 1000
            fun us(step: Step) = elapsed[step.ordinal] / 1000
            return Timing(total, us(Step.CROP), us(Step.COVERAGE), us(Step.COMPLETION), us(Step.REPAIR),
                us(Step.SAMPLES), us(Step.FOREGROUND), us(Step.RETRY), us(Step.RESIDUAL), us(Step.PATCH),
                total - elapsed.sumOf { it / 1000 })
        }
    }

    fun repair(imageWidth: Int, imageHeight: Int, sourceArgb: IntArray, masks: List<BlockMask>, coordinateScale: Float = 1f): Result {
        require(imageWidth > 0 && imageHeight > 0 && imageWidth.toLong() * imageHeight == sourceArgb.size.toLong())
        require(coordinateScale > 0f)
        val timer = Stopwatch()
        val blocks = ArrayList<BlockRepair>(masks.size)
        for (mask in masks) blocks.add(repairBlock(imageWidth, sourceArgb, mask, coordinateScale, timer))
        return Result(blocks, timer.finish())
    }

    private fun repairBlock(pageWidth: Int, page: IntArray, mask: BlockMask, scale: Float, timer: Stopwatch): BlockRepair {
        val bounds = mask.bounds
        val width = bounds.width
        val height = bounds.height
        val source = timer.measure(Step.CROP) {
            IntArray(mask.pixels.size).also { crop ->
                for (y in 0 until height) {
                    val start = (bounds.top + y) * pageWidth + bounds.left
                    page.copyInto(crop, y * width, start, start + width)
                }
            }
        }
        val coverage = timer.measure(Step.COVERAGE) {
            TextRepairSolidCoverage.plan(width, height, mask.pixels, mask.corePixels, scale)
        }
        val completion = timer.measure(Step.COMPLETION) {
            AdaptiveTextEraseCompletionPolicy.refine(width, height, source, coverage.repairMask, mask.supportPixels, mask.semanticPixels)
        }
        val allowed = BooleanArray(source.size) { true }
        val initial = timer.measure(Step.REPAIR) {
            MaskedBackgroundRepairer.repair(width, height, source, coverage.repairMask, allowed, completion.mask,
                allowDirectionalInterpolation = true, allowComplexBackgroundInterpolation = true, foregroundReferenceMask = mask.corePixels)
        }
        var pixels = initial.pixels
        val repaired = initial.repairedMask
        var addedDecisions: MutableList<ComponentDecision>? = null
        var painted = initial.repairedPixelCount
        val initialPainted = painted
        fun backgroundSamples(): IntArray = timer.measure(Step.SAMPLES) {
            val samples = IntArray(painted)
            var next = 0
            for (i in repaired.indices) if (repaired[i]) samples[next++] = pixels[i]
            samples
        }

        fun foreground(samples: IntArray): TextForegroundMaskCompleter.Result = timer.measure(Step.FOREGROUND) {
            TextForegroundMaskCompleter.complete(width, height, source, mask.corePixels, mask.supportPixels, samples)
        }

        val samples = backgroundSamples()
        val known = foreground(samples)
        val region = timer.measure(Step.FOREGROUND) {
            TextRegionForegroundRecovery.recover(width, height, source, known.mask, mask.semanticPixels, samples,
                initial.acceptedComponentCount > 0 && initial.dominantFillComponentCount == initial.decisions.size)
        }
        val required = coverage.repairMask.copyOf()
        var residual: BooleanArray? = null
        fun remaining(ink: BooleanArray, includeCoverage: Boolean): Int = timer.measure(Step.RESIDUAL) {
            var count = 0
            for (i in ink.indices) {
                if (ink[i]) required[i] = true
                val target = if (includeCoverage) required[i] else ink[i] && (mask.semanticPixels[i] || mask.supportPixels[i])
                val missing = target && !repaired[i]
                if (missing) {
                    count++
                    if (residual == null && painted > 0) residual = BooleanArray(source.size)
                }
                residual?.set(i, missing)
            }
            count
        }
        val firstResidual = remaining(region.mask, false)
        var missing = firstResidual
        var passes = 0
        while (missing > 0 && painted > 0 && passes < 2) {
            val remainingInk = checkNotNull(residual)
            val retry = timer.measure(Step.RETRY) {
                val patch = TextRepairSolidCoverage.plan(width, height, remainingInk, remainingInk, scale)
                for (i in patch.repairMask.indices) if (!mask.semanticPixels[i] && !mask.supportPixels[i] && !repaired[i]) patch.repairMask[i] = false
                MaskedBackgroundRepairer.repair(width, height, pixels, patch.repairMask, allowed,
                    allowDirectionalInterpolation = true, allowComplexBackgroundInterpolation = true, foregroundReferenceMask = remainingInk)
            }
            passes++
            if (retry.repairedPixelCount == 0) break
            val allDecisions = addedDecisions ?: ArrayList(initial.decisions).also { addedDecisions = it }
            allDecisions.addAll(retry.decisions)
            var added = 0
            for (i in repaired.indices) if (retry.repairedMask[i] && !repaired[i]) {
                repaired[i] = true
                added++
            }
            pixels = retry.pixels
            painted += added
            if (added == 0) break
            missing = remaining(foreground(backgroundSamples()).mask, true)
        }
        var semantic = 0
        var requiredCount = 0
        var requiredDone = 0
        val patch = timer.measure(Step.PATCH) {
            val output = if (painted == 0) null else IntArray(source.size)
            for (i in repaired.indices) {
                if (required[i]) requiredCount++
                if (!repaired[i]) continue
                if (mask.semanticPixels[i]) semantic++
                if (required[i]) requiredDone++
                output!![i] = pixels[i] or -0x1000000
            }
            output
        }
        val decisions = addedDecisions ?: initial.decisions
        return BlockRepair(mask.blockIndex, mask, coverage, completion, painted, decisions.count { it.accepted },
            decisions.size, patch, decisions, firstResidual, painted - initialPainted, passes > 0, passes,
            missing, semantic, requiredCount, requiredDone, region.addedPixels, region.reason)
    }
}
