package dev.clickn.translate.ui

import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class GalleryPickerRefreshTest {
    private val first = "content://picker.example/photos/first.jpg"
    private val second = "content://picker.example/photos/second.png"
    private val added = "content://picker.example/photos/added.webp"

    @Test fun reselectingTheSameUriReloadsOnlyThatPhoto() {
        val current = listOf(first, second)
        val old = GalleryPickerRefresh().afterPicker(current, current)
        val selection = GalleryTranslationWorkPolicy.mergeSelection(current, listOf(first, first))
        assertEquals(current, selection)
        val fresh = old.afterPicker(selection, listOf(first, first))
        assertTrue(fresh.revisionOf(first) > old.revisionOf(first))
        assertEquals(old.revisionOf(second), fresh.revisionOf(second))
        val retried = fresh.afterPicker(selection, listOf(first))
        assertTrue(retried.revisionOf(first) > fresh.revisionOf(first))
        assertEquals(fresh.revisionOf(second), retried.revisionOf(second))
    }

    @Test fun addingAThirdImagePreservesExistingLoadsAndReturningNoneDoesNothing() {
        val current = listOf(first, second)
        val old = GalleryPickerRefresh().afterPicker(current, current)
        assertSame(old, old.afterPicker(current, emptyList()))
        val selection = GalleryTranslationWorkPolicy.mergeSelection(current, listOf(added))
        val fresh = old.afterPicker(selection, listOf(added))
        assertEquals(listOf(first, second, added), selection)
        for (uri in current) assertEquals(old.revisionOf(uri), fresh.revisionOf(uri))
        assertTrue(fresh.revisionOf(added) > 0L)
    }

    @Test fun unrelatedAndRemovedPhotosDoNotKeepAReadRevision() {
        val oldUris = (1..GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK).map { "content://picker.example/photos/$it" }
        val refresh = GalleryPickerRefresh().afterPicker(oldUris, oldUris)
        val capped = GalleryTranslationWorkPolicy.mergeSelection(oldUris, listOf(added))
        assertSame(refresh, refresh.afterPicker(capped, listOf(added)))
        assertEquals(0L, refresh.revisionOf(added))
        val removed = oldUris.first()
        val current = GalleryTranslationWorkPolicy.mergeSelection(oldUris.drop(1), listOf(added))
        val fresh = refresh.afterPicker(current, listOf(added))
        assertEquals(0L, fresh.revisionOf(removed))
        assertEquals(refresh.revisionOf(oldUris.last()), fresh.revisionOf(oldUris.last()))
        assertTrue(fresh.revisionOf(added) > 0L)
    }

    @Test fun selectorUsesReadRevisionToReplaceBothBitmapStatesWithoutReplacingThePhoto() {
        val path = "src/main/java/dev/clickn/translate/ui/GalleryTranslationScreens.kt"
        val screen = (listOf(File(path), File("app", path)).firstOrNull(File::isFile)
            ?: error("Gallery source not found")).readText()
        assertTrue(screen.contains("pickerRefresh = pickerRefresh.afterPicker(selection, additions)"))
        assertTrue(screen.contains("loadRevision = pickerRefresh.revisionOf(uri)"))
        assertTrue(screen.contains("viewModel.imageDecoder, pickerRefresh.revisionOf(uri), tile"))
        assertTrue(screen.contains("val bitmap by key(loadRevision)"))
        assertTrue(screen.contains("-> android.graphics.Bitmap?)?) = key(source)"))
    }
}
