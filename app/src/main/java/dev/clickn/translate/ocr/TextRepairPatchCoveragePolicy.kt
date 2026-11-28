package dev.clickn.translate.ocr

internal object TextRepairPatchCoveragePolicy {
    fun canDisplay(
        repairedPixels: Int,
        residualPixels: Int,
        hasPatchPixels: Boolean,
        requiredCoveragePixels: Int = 0,
        repairedRequiredCoveragePixels: Int = requiredCoveragePixels,
        completionReliable: Boolean = true,
    ): Boolean {
        val completelyRepaired = repairedPixels > 0 && residualPixels == 0
        val coversTarget = requiredCoveragePixels <= 0 || repairedRequiredCoveragePixels >= requiredCoveragePixels
        return hasPatchPixels && completionReliable && completelyRepaired && coversTarget
    }
}
