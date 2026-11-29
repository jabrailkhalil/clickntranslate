package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class OverlayCountdownTest {
    private class Timer {
        var now = 0L
        val queued = mutableMapOf<Runnable,Long>()
        val countdown = OverlayCountdown({ now }, { delay, task -> queued[task] = now + delay }, { queued.remove(it) })
        fun next(at: Long) {
            now = at
            val entry = queued.entries.single()
            assertTrue(entry.value <= now)
            queued.remove(entry.key)
            entry.key.run()
        }
    }
    @Test fun lateMainThreadSkipsElapsedSecondsAndCaptureWaitsUntilCompositorHasCleared() {
        val timer = Timer()
        val frames = mutableListOf<String>()
        timer.countdown.start(4, { frames += it.toString() }, { frames += "removed" }, { frames += "capture" })
        timer.next(2600)
        assertEquals(listOf("4", "2"), frames)
        timer.next(4000)
        assertEquals(listOf("4", "2", "removed"), frames)
        assertEquals(4080L, timer.queued.values.single())
        timer.next(4080)
        assertEquals("capture", frames.last())
        assertTrue(timer.queued.isEmpty())
    }
    @Test fun replacementAndCancellationDuringCompositorDelayNeverStartTheOldCapture() {
        val timer = Timer()
        val captures = mutableListOf<String>()
        timer.countdown.start(1, {}, {}, { captures += "old" })
        val stale = timer.queued.keys.single()
        timer.countdown.start(0, {}, {}, { captures += "new" })
        stale.run()
        assertEquals(1, timer.queued.size)
        val late = timer.queued.keys.single()
        timer.countdown.cancel()
        late.run()
        assertTrue(captures.isEmpty())
        assertTrue(timer.queued.isEmpty())
    }
}
