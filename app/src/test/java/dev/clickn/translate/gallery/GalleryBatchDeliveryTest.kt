package dev.clickn.translate.gallery

import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class GalleryBatchDeliveryTest {
    @Test fun partialFailureReportsEachAttemptAndContinues() = runBlocking {
        val steps = mutableListOf<GalleryExportProgress>()
        val errors = mutableListOf<String>()
        val result = exportGalleryBatch(listOf("one", "two", "three"), { it }, steps::add,
            { name, _ -> errors += name }) { if (it == "two") throw IOException("destination closed") }
        assertEquals(GalleryExportResult(3, 2, 1), result)
        assertEquals(listOf("two"), errors)
        assertEquals(listOf(0, 1, 1, 2, 2, 3), steps.map { it.completed })
        assertEquals(listOf("one", "one", "two", "two", "three", "three"), steps.map { it.displayName })
        assertTrue(steps.all { it.total == 3 })
    }
    @Test fun cancellingAnItemStopsSubsequentWritesAndReportsNoSuccess() {
        val operations = mutableListOf<String>()
        val steps = mutableListOf<GalleryExportProgress>()
        assertThrows(CancellationException::class.java) { runBlocking {
            exportGalleryBatch(listOf("first", "second"), { it }, steps::add, { _, _ -> fail() }) {
                operations += it
                throw CancellationException("screen closed")
            }
        } }
        assertEquals(listOf("first"), operations)
        assertEquals(listOf(0), steps.map { it.completed })
    }
    @Test fun emptyFolderSelectionHasNoWritesOrEvents() = runBlocking {
        val result = exportGalleryBatch(emptyList<String>(), { it }, { fail() }, { _, _ -> fail() }) { fail() }
        assertEquals(GalleryExportResult(0, 0, 0), result)
    }
}
