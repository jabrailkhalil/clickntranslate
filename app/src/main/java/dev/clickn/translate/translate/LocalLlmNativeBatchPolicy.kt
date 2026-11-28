package dev.clickn.translate.translate

internal data class LocalLlmNativeBatchPlan<T>(
    val items: List<T>,
    val promptTokens: Int,
    val decodedPromptTokens: Int,
    val requiredKvTokens: Int,
    val nativeBatch: Boolean,
)

internal fun localLlmBatchResultUpdates(
    resultIndexes: List<Int>,
    translated: String?,
    elapsedMs: Long,
): List<BatchTranslationUpdate> =
    resultIndexes.map { index -> BatchTranslationUpdate(index, translated, elapsedMs = elapsedMs) }

internal object LocalLlmNativeBatchPolicy {
    const val CONTEXT_HEADROOM_TOKENS = 4
    val SUPPORTED_BATCH_SIZES: Set<Int> = setOf(1, 2, 4, 8)

    fun selectedBatchSize(requested: Int, nativeSequenceCapacity: Int): Int =
        if (requested in SUPPORTED_BATCH_SIZES) requested.coerceAtMost(nativeSequenceCapacity.coerceAtLeast(1)) else 1

    fun <T> plan(
        items: List<T>,
        requestedBatchSize: Int,
        configuredContextTokens: Int,
        engineContextTokens: Int,
        systemPromptTokens: Int,
        nativePromptBatchTokens: Int,
        nativeSequenceCapacity: Int,
        maxNewTokensPerItem: Int,
        promptTokenCount: (T) -> Int,
        effectivePromptTokenCount: ((List<T>) -> Int)? = null,
    ): List<LocalLlmNativeBatchPlan<T>> {
        val width = selectedBatchSize(requestedBatchSize, nativeSequenceCapacity)
        val costs = items.map(promptTokenCount)
        val system = systemPromptTokens.coerceAtLeast(0).toLong()
        val output = maxNewTokensPerItem.coerceAtLeast(1).toLong()
        val decodeLimit = nativePromptBatchTokens.coerceAtLeast(1)
        val sequenceContext = configuredContextTokens.takeIf { it > 0 } ?: engineContextTokens
        val contextLimit = sequenceContext.toLong() - CONTEXT_HEADROOM_TOKENS
        val kvLimit = engineContextTokens.toLong() - CONTEXT_HEADROOM_TOKENS

        fun fitsSequence(cost: Int): Boolean =
            cost > 0 && system + cost + output <= contextLimit

        val batches = mutableListOf<LocalLlmNativeBatchPlan<T>>()
        var start = 0
        while (start < items.size) {
            var end = start + 1
            var total = costs[start]
            var decoded = total
            var kv = system + total.coerceAtLeast(0) + output
            if (total <= decodeLimit && fitsSequence(total)) {
                while (end < items.size && end - start < width) {
                    val next = costs[end]
                    if (!fitsSequence(next)) break
                    val nextTotal = total.toLong() + next
                    val nextKv = kv + next + output
                    if (nextKv > kvLimit || nextTotal > Int.MAX_VALUE) break
                    val candidate = items.subList(start, end + 1)
                    val decode = effectivePromptTokenCount?.invoke(candidate) ?: nextTotal.toInt()
                    if (decode !in 1..decodeLimit) break
                    total = nextTotal.toInt()
                    decoded = decode
                    kv = nextKv
                    end++
                }
            }
            batches += LocalLlmNativeBatchPlan(
                items.subList(start, end).toList(), total, decoded, kv.coerceAtMost(Int.MAX_VALUE.toLong()).toInt(),
                nativeBatch = end - start > 1,
            )
            start = end
        }
        return batches
    }
}
