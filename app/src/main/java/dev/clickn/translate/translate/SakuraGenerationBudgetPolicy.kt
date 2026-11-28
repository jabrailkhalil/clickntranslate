package dev.clickn.translate.translate

internal data class SakuraGenerationBudget(
    val sourceTokens: Int,
    val configuredMaxNewTokens: Int,
    val effectiveMaxNewTokens: Int,
) {
    val adaptive: Boolean get() = effectiveMaxNewTokens < configuredMaxNewTokens
}

internal object SakuraGenerationBudgetPolicy {
    private fun estimate(sourceTokens: Int, lineCount: Int): Long =
        (3L * sourceTokens.coerceAtLeast(0) + 1) / 2 + 4L * lineCount + 16

    fun decide(configuredMaxNewTokens: Int, sourceTokens: Int, lineCount: Int): SakuraGenerationBudget {
        val ceiling = configuredMaxNewTokens.coerceAtLeast(1)
        val effective = if (lineCount < 2) ceiling else estimate(sourceTokens, lineCount)
            .coerceAtLeast(64).coerceAtMost(ceiling.toLong()).toInt()
        return SakuraGenerationBudget(sourceTokens.coerceAtLeast(0), ceiling, effective)
    }

    fun requiresPreSplit(configuredMaxNewTokens: Int, sourceTokens: Int, lineCount: Int): Boolean =
        lineCount > 1 && estimate(sourceTokens, lineCount) > configuredMaxNewTokens.coerceAtLeast(1)
}
