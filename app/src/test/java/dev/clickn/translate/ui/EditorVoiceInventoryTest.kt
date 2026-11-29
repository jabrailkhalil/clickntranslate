package dev.clickn.translate.ui

import dev.clickn.translate.tts.SystemTtsVoiceOption
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class EditorVoiceInventoryTest {
    private val installed = List(200) { SystemTtsVoiceOption("Voice $it", "en-US", it % 5 == 0) }

    @Test fun usableResultsRemainVisibleOnAnErrorAndAreReplacedAfterSuccessfulRefresh() = runBlocking {
        val old = EditorVoiceInventory(installed, loading = true)
        val offline = readEditorVoices(old) { throw java.io.IOException("offline") }
        assertFalse(offline.loading)
        assertEquals("offline", offline.error)
        assertSame(installed, offline.voices)
        val refreshed = readEditorVoices(offline) { emptyList() }
        assertEquals(EditorVoiceInventory(), refreshed)
    }

    @Test fun parentCancellationFromAProviderCannotPublishAnOlderReadAsFinished() = runBlocking {
        var published = false
        val reading = launch {
            readEditorVoices(EditorVoiceInventory()) {
                currentCoroutineContext().cancel()
                installed
            }
            published = true
        }
        reading.join()
        assertTrue(reading.isCancelled)
        assertFalse(published)
    }
}
