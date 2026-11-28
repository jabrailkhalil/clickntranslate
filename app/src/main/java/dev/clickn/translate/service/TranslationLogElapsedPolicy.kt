package dev.clickn.translate.service

internal object TranslationLogElapsedPolicy {
    fun resolve(
        developerOptionsEnabled: Boolean,
        batchCumulativeCompletionTimeEnabled: Boolean,
        itemElapsedMs: Long?,
        batchElapsedMs: Long,
    ): Long = when {
        itemElapsedMs == null -> batchElapsedMs
        developerOptionsEnabled && batchCumulativeCompletionTimeEnabled -> batchElapsedMs
        else -> itemElapsedMs
    }.coerceAtLeast(0L)
}
