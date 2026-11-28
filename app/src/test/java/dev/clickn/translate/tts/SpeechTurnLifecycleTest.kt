package dev.clickn.translate.tts

import org.junit.Assert.*
import org.junit.Test

class SpeechTurnLifecycleTest {
    @Test fun pauseResumesAtTheLastWholeCharacterAndEachAttemptHasANewId() {
        val turn = NativeSpeechTurn(4, "a🌍land")
        assertNull(turn.nextId())
        turn.configured = true
        val first = turn.nextId()
        assertNotNull(first)
        assertNull(turn.nextId())
        turn.position(2)
        turn.restartAfterPause()
        assertNotEquals(first, turn.nextId())
        assertEquals("🌍land", turn.remaining())
        turn.position(2)
        turn.restartAfterPause()
        assertNotNull(turn.nextId())
        assertEquals("land", turn.remaining())
        turn.position(Int.MAX_VALUE)
        turn.restartAfterPause()
        assertNull(turn.nextId())
    }

    @Test fun unavailableEngineGetsOneRetryWhileAPausedUtteranceGetsAFreshBudget() {
        val turn = NativeSpeechTurn(7, "test")
        turn.configured = true
        assertNotNull(turn.nextId())
        assertEquals(SystemTtsTerminalAction.RETRY, systemTtsTerminalAction(turn.hasStarted, turn.attempts))
        turn.releaseUtterance()
        assertNotNull(turn.nextId())
        assertEquals(SystemTtsTerminalAction.FINISH, systemTtsTerminalAction(false, turn.attempts))
        turn.restartAfterPause()
        assertNotNull(turn.nextId())
        assertEquals(1, turn.attempts)
    }
}
