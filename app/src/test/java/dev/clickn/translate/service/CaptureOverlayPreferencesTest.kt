package dev.clickn.translate.service

import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.Settings
import org.junit.Assert.*
import org.junit.Test

class CaptureOverlayPreferencesTest {
    @Test fun returningCaptureNeverRevertsChangesMadeWhileTheFrameWasInFlight() {
        val prefs = CaptureOverlayPreferences()
        val duringCapture = Settings().copy(floatingButtonSkill = FloatingSkill.LOOP, performanceOverlayEnabled = false)
        val latest = duringCapture.copy(floatingButtonSkill = FloatingSkill.WORD_SELECT, performanceOverlayEnabled = true)
        assertTrue(prefs.needsStyle(false))
        assertSame(duringCapture, prefs.style(duringCapture, false))
        prefs.applied(latest)
        assertFalse(prefs.needsStyle(false))
        assertSame(latest, prefs.style(duringCapture, false))
        assertTrue(prefs.needsStyle(true))
        assertSame(duringCapture, prefs.style(duringCapture, true))
    }

    @Test fun afterAnOverlayIsRecreatedTheFirstFrameCanInitializeItsOwnStyle() {
        val prefs = CaptureOverlayPreferences()
        val previous = Settings().copy(sourceLang = "ar")
        prefs.applied(previous)
        prefs.reset()
        val firstFrame = previous.copy(sourceLang = "en")
        assertTrue(prefs.needsStyle(false))
        assertSame(firstFrame, prefs.style(firstFrame, false))
    }
}
