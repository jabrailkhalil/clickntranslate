package dev.clickn.translate.capture

internal enum class LoopRoiStabilityDecision { WAIT, TRANSLATE_CACHED, RUN_FINAL_ROI_OCR, FALLBACK_TO_TEXT_STABILITY }

internal data class LoopRoiStabilityState(
    val previous: LoopRoiVisualFingerprint,
    val startedAtElapsedMs: Long,
    val stableSinceElapsedMs: Long,
    val changedSinceInitialOcr: Boolean = false,
    val changedObservationCount: Int = 0,
)

internal data class LoopRoiStabilityResult(
    val decision: LoopRoiStabilityDecision,
    val state: LoopRoiStabilityState,
    val similarity: Float,
)

internal object LoopRoiStabilityPolicy {
    const val DEFAULT_FALLBACK_TIMEOUT_MS = 2_000L

    fun start(fingerprint: LoopRoiVisualFingerprint, nowElapsedMs: Long) =
        LoopRoiStabilityState(fingerprint, nowElapsedMs, nowElapsedMs)

    fun observe(
        state: LoopRoiStabilityState, current: LoopRoiVisualFingerprint, similarityThreshold: Float,
        stableDurationMs: Long, nowElapsedMs: Long, fallbackTimeoutMs: Long = DEFAULT_FALLBACK_TIMEOUT_MS,
    ): LoopRoiStabilityResult {
        val score = LoopRoiVisualPolicy.similarity(state.previous, current)
        val stable = score >= LoopFrameChangePolicy.normalizeThreshold(similarityThreshold)
        val observed = if (stable) state.copy(previous = current) else state.copy(
            previous = current, changedSinceInitialOcr = true, stableSinceElapsedMs = nowElapsedMs,
            changedObservationCount = state.changedObservationCount + 1,
        )
        val ready = stable && (nowElapsedMs - observed.stableSinceElapsedMs).coerceAtLeast(0L) >=
            LoopFrameStabilityPolicy.normalizeStableDuration(stableDurationMs)
        val elapsed = nowElapsedMs - observed.startedAtElapsedMs
        val next = when {
            ready && observed.changedSinceInitialOcr -> LoopRoiStabilityDecision.RUN_FINAL_ROI_OCR
            ready -> LoopRoiStabilityDecision.TRANSLATE_CACHED
            observed.changedObservationCount >= 3 && elapsed >= fallbackTimeoutMs.coerceAtLeast(0L) ->
                LoopRoiStabilityDecision.FALLBACK_TO_TEXT_STABILITY
            else -> LoopRoiStabilityDecision.WAIT
        }
        return LoopRoiStabilityResult(next, observed, score)
    }
}

internal enum class LoopRoiFallbackEvent { ENTER, TEXT_STILL_WAITING, TEXT_FINISHED, RESET }

internal object LoopRoiFallbackPolicy {
    fun transition(active: Boolean, event: LoopRoiFallbackEvent): Boolean =
        event == LoopRoiFallbackEvent.ENTER || (active && event == LoopRoiFallbackEvent.TEXT_STILL_WAITING)
}
