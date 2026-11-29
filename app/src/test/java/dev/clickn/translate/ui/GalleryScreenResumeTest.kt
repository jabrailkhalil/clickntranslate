package dev.clickn.translate.ui

import dev.clickn.translate.gallery.GalleryExportResult
import dev.clickn.translate.gallery.GalleryTranslationItemEntity
import dev.clickn.translate.gallery.GalleryTranslationTaskEntity
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class GalleryScreenResumeTest {
    @Test fun noMissingTaskOrZeroResultFrameIsEmittedWhileEitherRoomQueryIsPending() = runTest {
        val tasks = MutableSharedFlow<GalleryTranslationTaskEntity?>(replay = 1)
        val items = MutableSharedFlow<List<GalleryTranslationItemEntity>>(replay = 1)
        val frames = mutableListOf<GalleryTaskContents>()
        val task = GalleryTranslationTaskEntity(id = "photos", createdAtMs = 3, sourceLang = "ja", targetLang = "en",
            ocrEngine = "ML_KIT", translatorEngine = "ML_KIT", presetName = "", settingsSnapshotJson = "{}", totalCount = 1)
        val item = GalleryTranslationItemEntity(id = "page", taskId = task.id, position = 0, sourceUri = "example:picture",
            displayName = "page", translatedText = "Moonlight", updatedAtMs = 3)
        val job = backgroundScope.launch { galleryTaskContents(tasks, items).toList(frames) }
        runCurrent()
        tasks.emit(task)
        runCurrent()
        assertTrue(frames.isEmpty())
        items.emit(listOf(item))
        runCurrent()
        assertEquals(listOf(GalleryTaskContents(task, listOf(item))), frames)
        tasks.emit(null)
        items.emit(emptyList())
        runCurrent()
        assertEquals(GalleryTaskContents(null, emptyList()), frames.last())
        job.cancelAndJoin()
    }

    @Test fun backgroundingDuringExportFeedbackLeavesTheSameReportForTheResumedScreen() = runTest {
        val state = GalleryExportSession(backgroundScope)
        state.start("gallery", 1) { GalleryExportResult(1, 1, 0) }
        runCurrent()
        val report = requireNotNull(state.report)
        val showing = CompletableDeferred<Unit>()
        val delivery = launch(start = CoroutineStart.UNDISPATCHED) {
            state.present(report) { showing.await() }
        }
        delivery.cancelAndJoin()
        assertSame(report, state.report)
        var shown = 0
        state.present(report) { shown++ }
        state.present(report) { shown++ }
        assertEquals(1, shown)
        assertNull(state.report)
    }
}
