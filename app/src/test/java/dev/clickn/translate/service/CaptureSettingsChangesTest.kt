package dev.clickn.translate.service

import dev.clickn.translate.capture.CaptureGeometryBarrier
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureSettingsChangesTest {
    @Test fun aDragDoesNotResetRecognitionAndTheFirstWindowPositionComesFromOneSnapshot() {
        val changes = CaptureSettingsChanges()
        val original = Settings().copy(floatingButtonX = 35, floatingButtonY = 71, sourceLang = "en")
        val first = changes.receive(original)
        assertTrue(first.initial)
        assertFalse(first.invalidatesCapture)
        assertFalse(first.retireLocalModel)
        val drag = changes.receive(original.copy(floatingButtonX = 184, floatingButtonY = 22))
        assertFalse(drag.initial)
        assertFalse(drag.invalidatesCapture)
        assertEquals(first.processing, drag.processing)
        val newLanguage = changes.receive(original.copy(sourceLang = "ar"))
        assertTrue(newLanguage.invalidatesCapture)
        assertEquals("ar", newLanguage.processing.sourceLang)
    }

    @Test fun repositioningOrLockingTheResultWindowDoesNotCancelANewCapture() {
        val changes = CaptureSettingsChanges()
        val geometry = CaptureGeometryBarrier()
        val original = Settings().copy(floatingWindowX = 512, floatingWindowY = 80)
        val initial = changes.receive(original)
        val active = geometry.snapshot()
        // Rotation can finish before the prior window's new position reaches DataStore.
        val moved = original.copy(floatingWindowX = 80, floatingWindowY = 512)
        val resized = moved.copy(floatingWindowWidthDp = 200, floatingWindowHeightDp = 230)
        val locked = resized.copy(floatingWindowLocked = true)
        for (next in listOf(moved, resized, locked)) {
            val change = changes.receive(next)
            if (change.invalidatesCapture) geometry.retire()
            assertTrue(geometry.isCurrent(active))
            assertEquals(initial.processing, change.processing)
        }
        assertTrue(changes.receive(locked.copy(captureRegion = CaptureRegion(10, 20, 90, 110))).invalidatesCapture)
    }

    @Test fun onlyLeavingTheNativeModelFamilySchedulesAnIdleRelease() {
        val changes = CaptureSettingsChanges()
        fun set(engine: TranslatorEngine) = changes.receive(Settings().copy(translatorEngine = engine)).retireLocalModel
        assertFalse(set(TranslatorEngine.LOCAL_SAKURA))
        assertFalse(set(TranslatorEngine.LOCAL_HY_MT2))
        assertTrue(set(TranslatorEngine.LIBRETRANSLATE))
        assertFalse(set(TranslatorEngine.LIBRETRANSLATE))
        assertFalse(set(TranslatorEngine.LOCAL_HY_MT2))
    }

    @Test fun rememberingAWordSelectionDoesNotCancelItsOwnCapture() {
        val changes = CaptureSettingsChanges()
        val geometry = CaptureGeometryBarrier()
        val initial = Settings(wordSelectRememberRegion = true)
        val before = changes.receive(initial)
        val generation = geometry.snapshot()
        val remembered = initial.copy(
            wordSelectLastRegion = CaptureRegion(20, 40, 240, 160),
            wordSelectLastRegionSavedScreenW = 1080,
            wordSelectLastRegionSavedScreenH = 2400,
        )
        // The preferences flow may emit before the selected-area pipeline starts.
        val saved = changes.receive(remembered)
        if (saved.invalidatesCapture) geometry.retire()
        assertTrue("Saving the picker bounds must not retire the pending capture", geometry.isCurrent(generation))
        assertEquals(before.processing, saved.processing)
        assertFalse(changes.receive(remembered.copy(wordSelectLastRegionSavedScreenW = 900)).invalidatesCapture)
        assertFalse(changes.receive(remembered.copy(wordSelectLastRegionSavedScreenH = 2100)).invalidatesCapture)
        assertTrue(changes.receive(remembered.copy(wordSelectRememberRegion = false)).invalidatesCapture)
    }

    @Test fun activeRegionChangeRejectsOldOcrButRememberingTheNewSelectionKeepsItsResult() = runTest {
        val geometry = CaptureGeometryBarrier()
        val batches = TranslationBatchGate()
        val changes = CaptureSettingsChanges()
        fun observe(settings: Settings) {
            if (changes.receive(settings).invalidatesCapture) geometry.retire { batches.invalidate() }
        }
        val first = Settings(wordSelectRememberRegion = true, captureRegion = CaptureRegion(0, 0, 120, 80))
        observe(first)
        val old = geometry.snapshot()
        assertTrue(geometry.bindBatch(1, old))
        batches.activate(1)
        val second = first.copy(captureRegion = CaptureRegion(120, 0, 240, 80))
        observe(second)
        assertFalse(geometry.bindBatch(1, old))
        assertTrue(geometry.bindBatch(2, geometry.snapshot()))
        batches.activate(2)
        // The save can also arrive after the next job acquired its frame.
        observe(second.copy(wordSelectLastRegion = second.captureRegion))
        val shown = mutableListOf<String>()
        try {
            inCurrentCaptureFrame(geometry, batches, 1) { shown += "old" }
            fail("A late result reached a different area")
        } catch (_: CancellationException) { }
        inCurrentCaptureFrame(geometry, batches, 2) { shown += "new" }
        assertEquals(listOf("new"), shown)
    }
}
