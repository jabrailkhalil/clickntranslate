package dev.clickn.translate.service

import org.junit.Assert.*
import org.junit.Test

class CaptureCountdownOwnershipTest {
    @Test fun staleCallbacksCannotStartPollingAfterAPauseOrASecondStart() {
        val owner = CaptureCountdownOwner()
        val first = owner.start()
        owner.stop()
        val second = owner.start()
        assertFalse(owner.pending(first))
        assertFalse(owner.finish(first))
        assertTrue(owner.pending(second))
        assertTrue(owner.finish(second))
        assertFalse(owner.finish(second))
    }

    @Test fun everyStoppedCountdownIgnoresAQueuedCompletionEvenIfToggledRapidly() {
        val owner = CaptureCountdownOwner()
        val delayed = List(1000) { owner.start() }
        owner.stop()
        delayed.asReversed().forEach { assertFalse(owner.finish(it)) }
    }
}
