package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test
import dev.clickn.translate.ocr.MangaMaskDebugDumpPolicy as Policy

class MangaArtifactRetentionTest {
    @Test fun removeCompleteOlderBatchesWithoutTouchingUnrelatedImages() {
        fun named(time: Long, set: Int, label: String) = Policy.StoredFile(Policy.fileName(time, set, label, 64, 32), 12L)
        val removed = listOf(named(100, 1, "input"), named(100, 1, "erase"))
        val keep = listOf(named(101, 1, "input"), named(101, 2, "input"), Policy.StoredFile("my-drawing.png", 100L))
        assertEquals(removed.sortedBy { it.name }, Policy.filesToDeleteBeforeWriting(
            keep + removed.reversed(), Policy.BatchId(101, 1), maximumRetainedSets = 2))
        assertNull(Policy.batchId("manga-mask-92233720368547758080-s7-image-10x10.png"))
        assertEquals("manga-mask-1-s2-mask-3x4.png", Policy.fileName(1, 2, "///", 3, 4))
    }
}
