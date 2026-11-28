package dev.clickn.translate.translate

internal data class SakuraOutputBudgetGroupPlan(val originalGroupCount: Int, val groups: List<SakuraContextGroup>) {
    val preSplit: Boolean get() = groups.size > originalGroupCount
}

internal object SakuraOutputBudgetGroupingPolicy {
    fun plan(
        groups: List<SakuraContextGroup>,
        configuredMaxNewTokens: Int,
        sourceTokenCount: (String) -> Int,
    ): SakuraOutputBudgetGroupPlan {
        val accepted = mutableListOf<SakuraContextGroup>()
        val pending = ArrayDeque<SakuraContextGroup>()
        for (group in groups) {
            pending.addLast(group)
            while (pending.isNotEmpty()) {
                val current = pending.removeLast()
                val lines = current.sourceLines
                if (lines.size < 2 || !SakuraGenerationBudgetPolicy.requiresPreSplit(
                        configuredMaxNewTokens, sourceTokenCount(current.joinedSource), lines.size,
                    )
                ) {
                    accepted += current
                    continue
                }
                val middle = lines.size / 2
                // Process the left half first to preserve original result and retry indexes.
                pending.addLast(SakuraContextGroup(current.startIndex + middle, lines.subList(middle, lines.size)))
                pending.addLast(SakuraContextGroup(current.startIndex, lines.subList(0, middle)))
            }
        }
        return SakuraOutputBudgetGroupPlan(groups.size, accepted)
    }
}
