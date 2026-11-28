package dev.clickn.translate.tts

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class SpeechToggleContractTest {
    @Test fun commandsAddressTheSelectedSectionAcrossSourceAndTranslation() = runBlocking {
        val actions = mutableListOf<String>()
        val states = MutableStateFlow(TtsPlaybackState())
        val voice = object : TtsEngine {
            override val playbackState = states
            override suspend fun speak(text: String, settings: Settings, playbackId: String) { actions.add("translation") }
            override suspend fun speakSource(text: String, settings: Settings, playbackId: String, evidence: List<TtsLanguageEvidence>) { actions.add("source") }
            override fun pause() { actions.add("pause") }
            override fun resume() { actions.add("resume") }
            override fun stop() = Unit
        }
        val p = Settings()
        voice.toggleSource("hola", p, "source")
        states.value = TtsPlaybackState(TtsPlaybackPhase.LOADING, "source", TtsPlaybackBackend.HTTP, 8)
        voice.toggleSource("hola", p, "source")
        voice.toggle("hello", p, "target")
        states.value = states.value.copy(phase = TtsPlaybackPhase.PAUSED, playbackId = "target")
        voice.toggle("hello", p, "target")
        assertEquals(listOf("source", "pause", "translation", "resume"), actions)
    }
}
