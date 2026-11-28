package dev.clickn.translate.capture

import dev.clickn.translate.data.LoopTriggerMode

internal enum class LoopActiveResultDecision { CAPTURE, KEEP_TRANSLATING, KEEP_VISIBLE }
internal enum class LoopIndicatorMode { COUNTDOWN, INDETERMINATE }
internal data class LoopIndicatorSpec(val mode: LoopIndicatorMode, val periodMs: Long)

internal object LoopRuntimePolicy {
    const val SMART_INDICATOR_PERIOD_MS: Long = 1600L

    fun usesStabilityPolling(mode: LoopTriggerMode): Boolean = mode != LoopTriggerMode.FIXED_INTERVAL

    fun pollingIntervalMs(
        configuredLoopIntervalMs: Long, mode: LoopTriggerMode, backendMinimumMs: Long,
        sourceResultPresent: Boolean = false,
    ): Long {
        val configured = configuredLoopIntervalMs.takeIf { it > 0 } ?: LoopFrameStabilityPolicy.DEFAULT_LOOP_INTERVAL_MS
        val interval = when {
            !usesStabilityPolling(mode) -> configured
            sourceResultPresent -> 1500L
            else -> minOf(LoopFrameStabilityPolicy.PROBE_INTERVAL_MS, configured)
        }
        return maxOf(interval, backendMinimumMs)
    }

    fun activeResultDecision(
        hasBlockingResult: Boolean, translationInFlight: Boolean, canCaptureCleanSource: Boolean = false,
    ): LoopActiveResultDecision = when {
        translationInFlight -> LoopActiveResultDecision.KEEP_TRANSLATING
        hasBlockingResult && !canCaptureCleanSource -> LoopActiveResultDecision.KEEP_VISIBLE
        else -> LoopActiveResultDecision.CAPTURE
    }

    fun sameSourceDuringTranslation(mode: LoopTriggerMode, sameFrame: Boolean, sameText: Boolean?): Boolean {
        if (mode == LoopTriggerMode.SETTLED_PAGE) return sameFrame && sameText != false
        return sameText ?: sameFrame
    }

    fun indicatorSpec(configuredLoopIntervalMs: Long, smartMode: Boolean): LoopIndicatorSpec {
        if (smartMode) return LoopIndicatorSpec(LoopIndicatorMode.INDETERMINATE, SMART_INDICATOR_PERIOD_MS)
        return LoopIndicatorSpec(
            LoopIndicatorMode.COUNTDOWN,
            pollingIntervalMs(configuredLoopIntervalMs, LoopTriggerMode.FIXED_INTERVAL, 0),
        )
    }
}
