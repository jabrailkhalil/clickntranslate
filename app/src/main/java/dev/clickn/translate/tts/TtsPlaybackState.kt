package dev.clickn.translate.tts

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class TtsPlaybackPhase { IDLE, LOADING, PLAYING, PAUSED }
enum class TtsPlaybackBackend { SYSTEM, HTTP }
enum class TtsPlaybackCommand { START, PAUSE, RESUME }
enum class TtsPlaybackButtonMode { SPEAK, PAUSE, RESUME }

data class TtsPlaybackState(
    val phase: TtsPlaybackPhase = TtsPlaybackPhase.IDLE,
    val playbackId: String? = null,
    val backend: TtsPlaybackBackend? = null,
    val token: Long = 0L,
) {
    // Legacy callers sometimes use the entire utterance as their identifier.
    override fun toString(): String = "TtsPlaybackState(phase=$phase, backend=$backend, token=$token)"
}

internal fun ttsPlaybackCommand(state: TtsPlaybackState, requestedPlaybackId: String): TtsPlaybackCommand {
    if (requestedPlaybackId != state.playbackId) return TtsPlaybackCommand.START
    return when (state.phase) {
        TtsPlaybackPhase.IDLE -> TtsPlaybackCommand.START
        TtsPlaybackPhase.PAUSED -> TtsPlaybackCommand.RESUME
        TtsPlaybackPhase.PLAYING, TtsPlaybackPhase.LOADING -> TtsPlaybackCommand.PAUSE
    }
}

internal fun ttsPlaybackButtonMode(state: TtsPlaybackState, playbackId: String): TtsPlaybackButtonMode =
    when (ttsPlaybackCommand(state, playbackId)) {
        TtsPlaybackCommand.START -> TtsPlaybackButtonMode.SPEAK
        TtsPlaybackCommand.PAUSE -> TtsPlaybackButtonMode.PAUSE
        TtsPlaybackCommand.RESUME -> TtsPlaybackButtonMode.RESUME
    }

internal fun systemTtsResumeOffset(text: String, lastRangeStart: Int): Int {
    val index = lastRangeStart.coerceIn(0, text.length)
    return if (index > 0 && index < text.length && text[index].isLowSurrogate() && text[index - 1].isHighSurrogate()) index - 1 else index
}

@Singleton
class TtsPlaybackCoordinator @Inject constructor() {
    private var generation = 0L
    private val idle = TtsPlaybackState()
    private val current = MutableStateFlow(idle)
    val state: StateFlow<TtsPlaybackState> = current.asStateFlow()

    @Synchronized fun begin(playbackId: String, backend: TtsPlaybackBackend): Long {
        generation++
        if (generation == 0L) generation++
        current.value = TtsPlaybackState(TtsPlaybackPhase.LOADING, playbackId, backend, generation)
        return generation
    }

    @Synchronized fun transition(token: Long, phase: TtsPlaybackPhase): Boolean {
        val before = current.value
        if (token == 0L || token != before.token) return false
        current.value = if (phase == TtsPlaybackPhase.IDLE) idle else before.copy(phase = phase)
        return true
    }

    fun finish(token: Long): Boolean = transition(token, TtsPlaybackPhase.IDLE)
    @Synchronized fun clear() { current.value = idle }
}
