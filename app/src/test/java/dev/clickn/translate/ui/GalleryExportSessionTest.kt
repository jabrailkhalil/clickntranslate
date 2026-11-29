package dev.clickn.translate.ui

import dev.clickn.translate.gallery.GalleryExportProgress
import dev.clickn.translate.gallery.GalleryExportResult
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class GalleryExportSessionTest {
    @Test fun rotationKeepsOneExportAndProgressClearsBeforeFeedbackIsConsumed() = runTest {
        val finish = CompletableDeferred<Unit>()
        val state = GalleryExportSession(backgroundScope)
        assertTrue(state.start("photos", 3) { observe ->
            observe(GalleryExportProgress(1,3,"second"))
            finish.await()
            GalleryExportResult(3,2,1)
        })
        assertFalse(state.start("second", 1) { error("Started twice") })
        runCurrent()
        assertEquals("second",state.progress?.displayName)
        finish.complete(Unit)
        runCurrent()
        assertNull(state.progress)
        assertNull(state.activeTask)
        val first = requireNotNull(state.report)
        assertEquals(2, first.result?.exported)
        assertTrue(state.start("second",1) { throw IllegalStateException("offline") })
        runCurrent()
        state.consume(first)
        assertEquals("offline",state.report?.error)
        state.consume(requireNotNull(state.report))
        assertNull(state.report)
    }
}
