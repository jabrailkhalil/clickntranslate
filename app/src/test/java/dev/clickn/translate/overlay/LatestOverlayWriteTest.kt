package dev.clickn.translate.overlay

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test

class LatestOverlayWriteTest {
    @Test fun rapidTurnsAndLockChangesPreserveTheLatestIndependentValues() = runTest {
        val positions = LatestOverlayWrite(this)
        val locked = LatestOverlayWrite(this)
        val started = CompletableDeferred<Unit>()
        val finish = CompletableDeferred<Unit>()
        val saved = mutableListOf<Int>()
        val savedLock = CompletableDeferred<Boolean>()
        positions.submit {
            started.complete(Unit)
            finish.await()
            saved += 1
        }
        started.await()
        val latest = CompletableDeferred<Unit>()
        (2..12).forEach { position ->
            positions.submit {
                saved += position
                if (position == 12) latest.complete(Unit)
            }
        }
        locked.submit { savedLock.complete(true) }
        locked.submit { savedLock.complete(false) }
        assertEquals(false, savedLock.await())
        assertEquals(emptyList<Int>(), saved)
        finish.complete(Unit)
        latest.await()
        assertEquals(listOf(1, 12), saved)
    }
}
