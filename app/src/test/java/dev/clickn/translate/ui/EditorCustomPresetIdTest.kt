package dev.clickn.translate.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class EditorCustomPresetIdTest {
    @Test fun consecutiveSavesNeverOverwriteAnotherDraftCreatedInTheSameMillisecond() {
        val ids = List(500) { newCustomPresetId() }
        assertEquals(ids.size, ids.distinct().size)
        assertTrue(ids.all { it.startsWith("custom_") })
    }
}
