package dev.clickn.translate.translate

internal enum class SakuraRetryStage { INITIAL, SALVAGE }

internal data class SakuraRetryPlan(
    val salvageGroups: List<SakuraContextGroup> = emptyList(),
    val isolatedIndexes: List<Int> = emptyList(),
) {
    companion object {
        val NONE = SakuraRetryPlan()
    }
}

internal object SakuraRetryPlanPolicy {
    fun structuralFailure(group: SakuraContextGroup, stage: SakuraRetryStage, retryEnabled: Boolean): SakuraRetryPlan {
        val lines = group.sourceLines
        if (!retryEnabled || lines.isEmpty() || group.startIndex < 0) return SakuraRetryPlan.NONE
        if (group.startIndex.toLong() + lines.lastIndex > Int.MAX_VALUE) {
            return rejectedLines(group, lines.indices.toList(), true)
        }
        if (stage == SakuraRetryStage.SALVAGE || lines.size == 1) {
            return SakuraRetryPlan(isolatedIndexes = lines.indices.map { group.startIndex + it })
        }
        val cut = lines.size / 2
        return SakuraRetryPlan(salvageGroups = listOf(
            SakuraContextGroup(group.startIndex, lines.take(cut)),
            SakuraContextGroup(group.startIndex + cut, lines.drop(cut)),
        ))
    }

    fun rejectedLines(group: SakuraContextGroup, rejectedLocalIndexes: List<Int>, retryEnabled: Boolean): SakuraRetryPlan {
        if (!retryEnabled || group.startIndex < 0) return SakuraRetryPlan.NONE
        val indexes = linkedSetOf<Int>()
        for (local in rejectedLocalIndexes) {
            if (local in group.sourceLines.indices && local <= Int.MAX_VALUE - group.startIndex) indexes += group.startIndex + local
        }
        return SakuraRetryPlan(isolatedIndexes = indexes.toList())
    }
}
