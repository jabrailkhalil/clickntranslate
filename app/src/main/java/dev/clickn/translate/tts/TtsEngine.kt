package dev.clickn.translate.tts

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.flow.StateFlow

/** A section can independently start speaking or control its currently active utterance. */
interface TtsEngine {
    val playbackState: StateFlow<TtsPlaybackState>
    suspend fun speak(text: String, settings: Settings, playbackId: String = text)
    suspend fun speakSource(text: String, settings: Settings, playbackId: String, evidence: List<TtsLanguageEvidence> = emptyList())

    suspend fun toggle(text: String, settings: Settings, playbackId: String) =
        applySpeechButton(playbackId) { speak(text, settings, playbackId) }

    suspend fun toggleSource(text: String, settings: Settings, playbackId: String, evidence: List<TtsLanguageEvidence> = emptyList()) =
        applySpeechButton(playbackId) { speakSource(text, settings, playbackId, evidence) }

    fun stop()
    fun pause()
    fun resume()
}

private suspend inline fun TtsEngine.applySpeechButton(id: String, start: () -> Unit) {
    when (ttsPlaybackCommand(playbackState.value, id)) {
        TtsPlaybackCommand.START -> start()
        TtsPlaybackCommand.RESUME -> resume()
        TtsPlaybackCommand.PAUSE -> pause()
    }
}
