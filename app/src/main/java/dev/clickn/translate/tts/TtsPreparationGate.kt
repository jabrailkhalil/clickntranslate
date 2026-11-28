package dev.clickn.translate.tts

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first

internal class TtsPreparationGate(private val coordinator: TtsPlaybackCoordinator) {
    private val pendingToken = MutableStateFlow(0L)

    fun begin(token: Long) { pendingToken.value = token }
    fun finish(token: Long) { pendingToken.compareAndSet(token, 0L) }
    fun clear() { pendingToken.value = 0L }

    private fun switchTo(phase: TtsPlaybackPhase): Boolean {
        val owner = pendingToken.value
        return owner != 0L && coordinator.transition(owner, phase)
    }

    fun pause() = switchTo(TtsPlaybackPhase.PAUSED)
    fun resume() = switchTo(TtsPlaybackPhase.LOADING)

    suspend fun awaitReady(token: Long): Boolean {
        fun readiness(pending: Long, state: TtsPlaybackState): Boolean? = when {
            pending != token || state.token != token || token == 0L -> false
            state.phase == TtsPlaybackPhase.PAUSED -> null
            else -> true
        }
        readiness(pendingToken.value, coordinator.state.value)?.let { return it }
        return pendingToken.combine(coordinator.state, ::readiness).first { it != null } == true
    }
}
