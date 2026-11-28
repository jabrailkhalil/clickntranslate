package dev.clickn.translate.network

internal enum class ScreenPowerEvent { SCREEN_OFF, SCREEN_ON, USER_PRESENT, OTHER }

internal data class ScreenWakeRecoveryState(
    val screenOffAtElapsedMs: Long? = null,
    val recoveryPending: Boolean = false,
)

internal data class ScreenWakeRecoveryDecision(
    val state: ScreenWakeRecoveryState,
    val evictIdleConnections: Boolean,
    val screenOffDurationMs: Long? = null,
)

internal object ScreenWakeRecoveryPolicy {
    private val awake = ScreenWakeRecoveryState()

    fun initialState(isInteractive: Boolean, nowElapsedMs: Long) =
        if (isInteractive) awake else ScreenWakeRecoveryState(nowElapsedMs, recoveryPending = true)

    fun transition(
        state: ScreenWakeRecoveryState,
        event: ScreenPowerEvent,
        nowElapsedMs: Long,
    ): ScreenWakeRecoveryDecision = when (event) {
        ScreenPowerEvent.SCREEN_OFF -> ScreenWakeRecoveryDecision(
            ScreenWakeRecoveryState(state.screenOffAtElapsedMs ?: nowElapsedMs, recoveryPending = true), false,
        )
        ScreenPowerEvent.SCREEN_ON, ScreenPowerEvent.USER_PRESENT ->
            if (state.recoveryPending) {
                val duration = state.screenOffAtElapsedMs?.let { (nowElapsedMs - it).coerceAtLeast(0) }
                ScreenWakeRecoveryDecision(awake, true, duration)
            } else ScreenWakeRecoveryDecision(state, false)
        ScreenPowerEvent.OTHER -> ScreenWakeRecoveryDecision(state, false)
    }
}
