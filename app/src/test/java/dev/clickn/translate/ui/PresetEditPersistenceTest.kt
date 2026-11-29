package dev.clickn.translate.ui

import dev.clickn.translate.R
import dev.clickn.translate.data.SecureSettingsUnavailableException
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class PresetEditPersistenceTest {
    @Test fun storageFailureKeepsTheOperationAvailableForAnExplicitRetry() = runTest {
        val messages = mutableListOf<Int>()
        var attempts = 0
        var stored = "before"
        val edit: suspend () -> Unit = {
            if (++attempts == 1) throw IOException("private path or key details")
            stored = "after"
        }

        performPresetEdit(edit, messages::add)
        assertEquals("before", stored)
        assertEquals(1, attempts)
        assertEquals(listOf(R.string.setup_settings_write_failed), messages)
        performPresetEdit(edit, messages::add)
        assertEquals("after", stored)
        assertEquals(2, attempts)
        assertEquals(1, messages.size)
    }

    @Test fun unavailableKeystoreHasItsOwnInstructionsAndCancellationEscapes() = runTest {
        val messages = mutableListOf<Int>()
        performPresetEdit({ throw SecureSettingsUnavailableException() }, messages::add)
        assertEquals(listOf(R.string.settings_secure_storage_unavailable), messages)
        val cancelled = CancellationException("screen closed")
        val failure = runCatching { performPresetEdit({ throw cancelled }, messages::add) }.exceptionOrNull()
        assertSame(cancelled, failure)
        assertEquals(1, messages.size)
    }
}
