package dev.clickn.translate.tts

import org.junit.Assert.*
import org.junit.Test

class SpeechIdentityTest {
    @Test fun retiringACallbackClearsItsOwnershipAndNeverLogsTheTextId() {
        val c = TtsPlaybackCoordinator()
        val id = c.begin("a private document", TtsPlaybackBackend.SYSTEM)
        assertFalse(c.state.value.toString().contains("private document"))
        assertFalse(c.finish(0))
        assertTrue(c.transition(id, TtsPlaybackPhase.IDLE))
        assertEquals(TtsPlaybackState(), c.state.value)
        assertFalse(c.finish(id))
    }
    @Test fun resumeKeepsSupplementaryCharactersWhole() {
        assertEquals(1, systemTtsResumeOffset("a🌍b", 2))
        assertEquals(3, systemTtsResumeOffset("a🌍b", 3))
    }
}
