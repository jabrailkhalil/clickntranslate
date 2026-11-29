package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GlossarySettingsProjectionTest {
    @org.junit.Test fun editorUsesOneSettingsSnapshotWhenForegroundAccessIsUnavailable() = kotlinx.coroutines.runBlocking {
        var reads = 0
        val result = readGlossaryEditorContext(
            {
                reads++
                dev.clickn.translate.data.Settings(sourceLang = "ar", targetLang = "ru")
            },
            { throw SecurityException("permission denied") },
        )
        org.junit.Assert.assertEquals(1, reads)
        org.junit.Assert.assertEquals("ar", result.source)
        org.junit.Assert.assertEquals("ru", result.target)
        org.junit.Assert.assertNull(result.app)
        val failure = runCatching { readGlossaryEditorContext({ throw java.io.IOException("storage busy") }, { error("no settings") }) }.exceptionOrNull()
        org.junit.Assert.assertTrue(failure is java.io.IOException)
        val cancelled = runCatching { readGlossaryEditorContext({ dev.clickn.translate.data.Settings() }, { throw kotlinx.coroutines.CancellationException() }) }.exceptionOrNull()
        org.junit.Assert.assertTrue(cancelled is kotlinx.coroutines.CancellationException)
    }

    @Test fun visibleSwitchesShareOneSettingsReadAndStopWhenTheLastCollectorLeaves() = runTest {
        var starts = 0
        var stops = 0
        val stored = MutableStateFlow(Settings(mangaSoundEffectsEnabled = true, translationMemoryEnabled = false))
        val switches = GlossarySwitchStates(flow {
            starts++
            try { emitAll(stored) } finally { stops++ }
        }, backgroundScope)
        assertEquals(0, starts)
        val controls = listOf(switches.preserveSource, switches.mangaSounds, switches.glossary, switches.memory)
        val readers = controls.map { control -> backgroundScope.launch { control.collect() } }
        runCurrent()
        assertEquals(1, starts)
        assertTrue(switches.mangaSounds.value)
        assertEquals(false, switches.memory.value)
        assertEquals(true, switches.preserveSource.value)
        stored.value = stored.value.copy(mangaSoundEffectsEnabled = false, translationMemoryEnabled = true)
        runCurrent()
        assertFalse(switches.mangaSounds.value)
        assertEquals(true, switches.memory.value)
        readers.forEach { it.cancel() }
        runCurrent()
        advanceTimeBy(5_001)
        runCurrent()
        assertEquals(1, stops)
    }
}
