package dev.clickn.translate.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class EditorMlKitInventoryTest {
    @Test fun pickerAndMissingPairUseOneInventorySnapshot() = runBlocking {
        var calls = 0
        val status = loadEditorMlKitInventory("fr", "de") { calls++; setOf("fr", "ja") }
        assertEquals(1, calls)
        assertEquals(setOf("fr", "ja"), status.installed)
        assertEquals(setOf("de"), status.missing)
        assertEquals("fr" to "de", status.pair)
        assertNull(loadEditorMlKitInventory("auto", "de") { emptySet() }.pair)
        assertEquals(emptySet<String>(), loadEditorMlKitInventory("en", "en") { throw IllegalStateException() }.missing)
    }

    @Test fun screenChangesCancelTheReadAndIoErrorsKeepAnUnknownStatus() = runBlocking {
        var finished = false
        try {
            loadEditorMlKitInventory("de", "en") { throw CancellationException("new selection") }
            finished = true
        } catch (expected: CancellationException) {
            assertEquals("new selection", expected.message)
        }
        assertFalse(finished)
        val unavailable = loadEditorMlKitInventory("es", "en") { throw java.io.IOException() }
        assertNull(unavailable.installed)
        assertNull(unavailable.missing)
    }
}
