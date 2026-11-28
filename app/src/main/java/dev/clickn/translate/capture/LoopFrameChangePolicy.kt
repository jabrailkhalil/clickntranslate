package dev.clickn.translate.capture

internal data class LoopFrameFingerprint(
    val width: Int,
    val height: Int,
    val contextId: Int,
    val exactHash: Long,
    val luminanceSample: ByteArray,
)

internal enum class LoopFramePreOcrDecision {
    PROCESS, SKIP_EXACT_FRAME, PROCESS_SIMILAR_FRAME
}

internal data class LoopFramePreOcrResult(
    val decision: LoopFramePreOcrDecision,
    val similarity: Float? = null,
)

internal object LoopFrameChangePolicy {
    const val DEFAULT_SIMILARITY_THRESHOLD = 0.95f
    const val MIN_SIMILARITY_THRESHOLD = 0.50f
    const val MAX_SIMILARITY_THRESHOLD = 0.99f

    private val newFrame = LoopFramePreOcrResult(LoopFramePreOcrDecision.PROCESS)
    private val unchangedFrame = LoopFramePreOcrResult(LoopFramePreOcrDecision.SKIP_EXACT_FRAME, 1f)

    fun normalizeThreshold(value: Float): Float = when {
        value.isFinite() -> value.coerceIn(MIN_SIMILARITY_THRESHOLD, MAX_SIMILARITY_THRESHOLD)
        else -> DEFAULT_SIMILARITY_THRESHOLD
    }

    fun beforeOcr(
        previous: LoopFrameFingerprint?,
        current: LoopFrameFingerprint,
        enabled: Boolean,
        similarityThreshold: Float,
    ): LoopFramePreOcrResult {
        if (!enabled || previous == null) return newFrame
        if (current.width != previous.width || current.height != previous.height ||
            current.contextId != previous.contextId) return newFrame
        if (current.exactHash == previous.exactHash) return unchangedFrame

        val score = similarity(previous.luminanceSample, current.luminanceSample)
        val decision = if (score >= normalizeThreshold(similarityThreshold)) {
            LoopFramePreOcrDecision.PROCESS_SIMILAR_FRAME
        } else {
            LoopFramePreOcrDecision.PROCESS
        }
        return LoopFramePreOcrResult(decision, score)
    }

    fun similarity(previous: ByteArray, current: ByteArray): Float {
        if (current.isEmpty() || current.size != previous.size) return 0f
        var totalDistance = 0L
        for (i in current.indices) {
            val now = current[i].toInt() and 255
            val then = previous[i].toInt() and 255
            totalDistance += kotlin.math.abs(now - then)
        }
        return 1f - totalDistance / (255f * current.size)
    }

    fun shouldSkipTranslation(
        preOcrDecision: LoopFramePreOcrDecision,
        previousOcrText: String?,
        currentOcrText: String,
    ) = preOcrDecision == LoopFramePreOcrDecision.PROCESS_SIMILAR_FRAME && currentOcrText == previousOcrText

    fun normalizeOcrText(blockTexts: List<String>): String = buildString {
        for (block in blockTexts) {
            val first = block.indexOfFirst { !it.isWhitespace() }
            if (first < 0) continue
            val last = block.indexOfLast { !it.isWhitespace() }
            if (isNotEmpty()) append('\n')
            var pendingSpace = false
            for (i in first..last) {
                val char = block[i]
                if (char == ' ' || char in '\t'..'\r') {
                    pendingSpace = true
                } else {
                    if (pendingSpace) append(' ')
                    append(char)
                    pendingSpace = false
                }
            }
        }
    }
}
