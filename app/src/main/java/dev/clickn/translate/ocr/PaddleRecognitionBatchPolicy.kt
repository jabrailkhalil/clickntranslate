package dev.clickn.translate.ocr

internal object PaddleRecognitionBatchPolicy {
    const val DEFAULT_BATCH_SIZE = 4

    /** Keep similarly sized crops together; ONNX pads each batch to its widest image. */
    fun plan(
        targetWidths: List<Int>,
        maxBatchSize: Int = DEFAULT_BATCH_SIZE,
        maxWidthRatio: Float = 2f,
    ): List<List<Int>> {
        if (targetWidths.isEmpty()) return emptyList()
        val limit = maxBatchSize.coerceAtLeast(1)
        val ratio = if (maxWidthRatio.isFinite()) maxOf(1f, maxWidthRatio) else 1f
        val order = targetWidths.indices.sortedBy { targetWidths[it].coerceAtLeast(1) }
        return buildList {
            var first = 0
            while (first < order.size) {
                val widest = targetWidths[order[first]].coerceAtLeast(1) * ratio
                var end = first + 1
                while (end < order.size && end - first < limit && targetWidths[order[end]].coerceAtLeast(1) <= widest) end++
                add(order.subList(first, end))
                first = end
            }
        }
    }
}
