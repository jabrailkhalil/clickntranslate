package dev.clickn.translate.gallery

import org.junit.Assert.*
import org.junit.Test

class GalleryPersistedStatePolicyTest {
    @Test fun onlyLiveTasksCanAcquireNewItemsAndOnlyFailedTerminalTasksOfferExplicitRetry() {
        assertEquals(setOf("QUEUED", "RUNNING", "WAITING_RETRY"), GalleryTaskStatus.entries.filter { it.canRun }.map { it.name }.toSet())
        assertEquals(setOf("PARTIAL", "FAILED", "CANCELED"), GalleryTaskStatus.entries.filter { it.canRetryFailures }.map { it.name }.toSet())
    }

    @Test fun segmentFromEarlierJsonCanBeRestoredToRecognitionWithUnknownMetadata() {
        val oldJson = """{"sourceText":"影","translatedText":"shadow","confidence":0.7,"sourceBoxes":[],"boundingBox":{"left":1,"top":2,"right":3,"bottom":4}}"""
        val segment = kotlinx.serialization.json.Json.decodeFromString<GalleryTranslationSegment>(oldJson)
        val block = segment.toRecognizedBlock()
        assertEquals("影", block.text)
        assertEquals("UNKNOWN", block.regionGranularity.name)
        assertNull(block.layoutOrientation)
        assertEquals(0, block.presentationRotationDegrees)
    }
}
