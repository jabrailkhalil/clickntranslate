package dev.clickn.translate.overlay

import dev.clickn.translate.tts.TtsPlaybackButtonMode
import dev.clickn.translate.tts.TtsPlaybackState
import dev.clickn.translate.tts.ttsPlaybackButtonMode
import kotlinx.coroutines.flow.StateFlow

data class TtsPlaybackAction(
    val playbackId: String,
    val playbackState: StateFlow<TtsPlaybackState>,
    val onToggle: (String) -> Unit,
    val onStart: (String) -> Unit,
) {
    internal fun mode(state: TtsPlaybackState): TtsPlaybackButtonMode = ttsPlaybackButtonMode(state, playbackId)
}
