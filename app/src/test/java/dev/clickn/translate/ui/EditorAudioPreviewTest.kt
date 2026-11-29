package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import dev.clickn.translate.tts.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test

class EditorAudioPreviewTest {
    @Test fun closingEditorStopsItsSampleAndItsVoiceDesignTrialButKeepsOtherAudioPlaying() {
        val engine = object : TtsEngine {
            override val playbackState = MutableStateFlow(TtsPlaybackState())
            var stops = 0
            override suspend fun speak(text: String, settings: Settings, playbackId: String) {}
            override suspend fun speakSource(text: String, settings: Settings, playbackId: String, evidence: List<TtsLanguageEvidence>) {}
            override fun stop() { stops++; playbackState.value = TtsPlaybackState() }
            override fun pause() {}
            override fun resume() {}
        }
        val editor = SettingsAudioPreview("editor-one")
        val other = SettingsAudioPreview("editor-two")
        for (audio in listOf("floating-result", other.speechId, other.trialId, editor.speechId, editor.trialId)) {
            engine.playbackState.value = TtsPlaybackState(TtsPlaybackPhase.PLAYING, audio)
            val before = engine.stops
            editor.stop(engine)
            if (audio == editor.speechId || audio == editor.trialId) {
                assertEquals(before + 1, engine.stops)
                assertNull(engine.playbackState.value.playbackId)
            } else {
                assertEquals(before, engine.stops)
                assertEquals(audio, engine.playbackState.value.playbackId)
            }
        }
    }
}
