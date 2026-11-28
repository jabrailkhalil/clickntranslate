package dev.clickn.translate.ocr

internal object SemanticBoxMergePolicy {
    fun isLineLevel(granularity: TextRegionGranularity): Boolean =
        granularity == TextRegionGranularity.LINE || granularity == TextRegionGranularity.UNKNOWN

    fun isMergeEligible(
        granularity: TextRegionGranularity,
        parentRegionId: Int?,
        mergeStandaloneFreeText: Boolean = false,
    ): Boolean = when (granularity) {
        TextRegionGranularity.UNKNOWN, TextRegionGranularity.LINE -> true
        TextRegionGranularity.BUBBLE -> parentRegionId == null
        TextRegionGranularity.FREE_TEXT -> mergeStandaloneFreeText && parentRegionId == null
        TextRegionGranularity.PARAGRAPH -> false
    }

    fun <T> mergeEligibleRuns(
        items: List<T>,
        isEligible: (T) -> Boolean,
        mergeRun: (List<T>) -> List<T>,
    ): List<T> {
        val output = ArrayList<T>(items.size)
        var run: ArrayList<T>? = null
        for (item in items) {
            if (isEligible(item)) {
                val current = run ?: ArrayList<T>().also { run = it }
                current.add(item)
            } else {
                run?.let { output.addAll(mergeRun(it)) }
                run = null
                output.add(item)
            }
        }
        run?.let { output.addAll(mergeRun(it)) }
        return output
    }
}
