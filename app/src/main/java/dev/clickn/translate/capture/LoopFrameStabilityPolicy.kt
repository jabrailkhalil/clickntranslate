package dev.clickn.translate.capture

import dev.clickn.translate.data.Settings

internal enum class LoopFrameStabilityDecision { PROCESS, PROBE_TEXT_STABILITY, WAIT_FOR_STABLE_FRAME, SKIP_ALREADY_PROCESSED }

internal enum class LoopFramePostOcrDecision { TRANSLATE, WAIT_FOR_STABLE_TEXT, SKIP_ALREADY_PROCESSED }

internal data class LoopFrameStabilityState(
    val previous: LoopFrameFingerprint? = null,
    val stableSinceElapsedMs: Long = 0,
    val lastProcessedExactHash: Long? = null,
    val lastTextProbeElapsedMs: Long = 0,
    val previousOcrText: String? = null,
    val textStableSinceElapsedMs: Long = 0,
    val lastProcessedOcrText: String? = null,
    val maxObservedOcrTextLength: Int = 0,
)

internal data class LoopFrameStabilityResult(val decision: LoopFrameStabilityDecision, val state: LoopFrameStabilityState)

internal data class LoopFramePostOcrResult(
    val decision: LoopFramePostOcrDecision, val state: LoopFrameStabilityState, val textObservation: LoopOcrTextObservation? = null,
)

internal object LoopFrameStabilityPolicy {
    const val DEFAULT_STABLE_DURATION_MS = Settings.DEFAULT_LOOP_TEXT_STABLE_DURATION_MS
    const val MIN_STABLE_DURATION_MS = 200L
    const val MAX_STABLE_DURATION_MS = 2_000L
    const val PROBE_INTERVAL_MS = 200L
    const val DEFAULT_LOOP_INTERVAL_MS = 2_000L

    fun normalizeStableDuration(value: Long) = value.coerceIn(MIN_STABLE_DURATION_MS, MAX_STABLE_DURATION_MS)

    fun pollingIntervalMs(configuredLoopIntervalMs: Long, enabled: Boolean): Long {
        val interval = if (configuredLoopIntervalMs <= 0) DEFAULT_LOOP_INTERVAL_MS else configuredLoopIntervalMs
        return if (enabled) minOf(PROBE_INTERVAL_MS, interval) else interval
    }

    fun beforeOcr(
        state: LoopFrameStabilityState, current: LoopFrameFingerprint, enabled: Boolean, allowTextStabilityProbe: Boolean,
        skipAlreadyProcessed: Boolean = true, stableDurationMs: Long, nowElapsedMs: Long,
    ): LoopFrameStabilityResult {
        if (!enabled) return LoopFrameStabilityResult(LoopFrameStabilityDecision.PROCESS,
            state.copy(previous = current, stableSinceElapsedMs = nowElapsedMs, lastTextProbeElapsedMs = nowElapsedMs))
        val last = state.previous
        val sameSource = last != null && last.width == current.width && last.height == current.height && last.contextId == current.contextId
        val samePixels = sameSource && last?.exactHash == current.exactHash
        val recent = if (sameSource) state else LoopFrameStabilityState()
        val next = recent.copy(
            previous = current,
            stableSinceElapsedMs = if (samePixels) recent.stableSinceElapsedMs else nowElapsedMs,
            lastTextProbeElapsedMs = if (!sameSource || !samePixels && allowTextStabilityProbe) nowElapsedMs else recent.lastTextProbeElapsedMs,
        )
        val verdict = when {
            !samePixels && allowTextStabilityProbe -> LoopFrameStabilityDecision.PROBE_TEXT_STABILITY
            !samePixels -> LoopFrameStabilityDecision.WAIT_FOR_STABLE_FRAME
            skipAlreadyProcessed && current.exactHash == next.lastProcessedExactHash -> LoopFrameStabilityDecision.SKIP_ALREADY_PROCESSED
            nowElapsedMs - next.stableSinceElapsedMs >= normalizeStableDuration(stableDurationMs) -> LoopFrameStabilityDecision.PROCESS
            else -> LoopFrameStabilityDecision.WAIT_FOR_STABLE_FRAME
        }
        return LoopFrameStabilityResult(verdict, next)
    }

    fun afterOcr(
        state: LoopFrameStabilityState, current: LoopFrameFingerprint?, trigger: LoopFrameStabilityDecision, normalizedOcrText: String,
        enabled: Boolean, skipAlreadyProcessed: Boolean = true, stableDurationMs: Long, nowElapsedMs: Long,
    ): LoopFramePostOcrResult {
        if (!enabled) return LoopFramePostOcrResult(LoopFramePostOcrDecision.TRANSLATE, state)
        val previousTranslation = state.lastProcessedOcrText
        if (skipAlreadyProcessed && previousTranslation != null && normalizedOcrText.isNotEmpty()) {
            val duplicate = LoopOcrTextStabilityPolicy.compareToProcessedText(previousTranslation, normalizedOcrText)
            if (LoopOcrTextStabilityPolicy.isLikelySameProcessedText(duplicate)) {
                val next = record(state, current, normalizedOcrText, previousTranslation)
                return LoopFramePostOcrResult(LoopFramePostOcrDecision.SKIP_ALREADY_PROCESSED, next, duplicate)
            }
        }
        val observation = if (trigger == LoopFrameStabilityDecision.PROCESS) null else
            LoopOcrTextStabilityPolicy.observe(state.previousOcrText, normalizedOcrText, state.maxObservedOcrTextLength)
        if (observation != null) {
            val since = if (observation.shouldResetStableTimer) nowElapsedMs else state.textStableSinceElapsedMs
            if (observation.shouldResetStableTimer || nowElapsedMs - since < normalizeStableDuration(stableDurationMs)) {
                val next = state.copy(previousOcrText = normalizedOcrText, textStableSinceElapsedMs = since,
                    maxObservedOcrTextLength = observation.maxObservedLength)
                return LoopFramePostOcrResult(LoopFramePostOcrDecision.WAIT_FOR_STABLE_TEXT, next, observation)
            }
        }
        val decision = if (normalizedOcrText.isEmpty()) LoopFramePostOcrDecision.SKIP_ALREADY_PROCESSED else LoopFramePostOcrDecision.TRANSLATE
        return LoopFramePostOcrResult(decision, markProcessed(state, current, normalizedOcrText), observation)
    }

    fun markProcessed(state: LoopFrameStabilityState, current: LoopFrameFingerprint?, normalizedOcrText: String? = state.previousOcrText) =
        record(state, current, normalizedOcrText, normalizedOcrText)

    private fun record(state: LoopFrameStabilityState, current: LoopFrameFingerprint?, read: String?, translated: String?) =
        state.copy(previous = current ?: state.previous, lastProcessedExactHash = current?.exactHash ?: state.lastProcessedExactHash,
            previousOcrText = read, lastProcessedOcrText = translated)
}
