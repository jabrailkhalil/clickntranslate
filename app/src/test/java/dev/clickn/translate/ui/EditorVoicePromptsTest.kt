package dev.clickn.translate.ui

import dev.clickn.translate.data.MimoTtsModel
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class EditorVoicePromptsTest {
    @Test fun oldNetworkResponseCannotReplaceLaterTypingEvenIfTextWasRestored() = runBlocking {
        val prompts = EditorVoicePrompts(this)
        val field = prompts[MimoTtsModel.VOICE_DESIGN]
        field.edit("Soft")
        val started = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        var requests = 0
        field.generate("empty", { "old error" }) { requests++; started.complete(Unit); withContext(NonCancellable) { release.await() }; "obsolete" }
        started.await()
        field.generate("empty", { "duplicate" }) { requests++; "must not run" }
        field.edit("Soft and lively")
        field.edit("Soft")
        field.generate("empty", { "new error" }) { "fresh result" }
        yield()
        release.complete(Unit)
        yield()
        assertEquals(1, requests)
        assertEquals("fresh result", field.text)
        assertFalse(field.running)
        assertNull(field.message)
    }

    @Test fun modesKeepIndependentTextIndependentErrorsAndReleasePendingRequestsOnExit() = runBlocking {
        val form = EditorVoicePrompts(this)
        val preset = form[MimoTtsModel.PRESET]
        val clone = form[MimoTtsModel.VOICE_CLONE]
        var calls = 0
        clone.generate("enter a description", { "error" }) { calls++; "unexpected response" }
        assertEquals("enter a description", clone.message)
        assertEquals(0, calls)
        preset.edit("quiet")
        clone.edit("just like the sample")
        val started = CompletableDeferred<Unit>()
        val stopped = CompletableDeferred<Unit>()
        preset.generate("empty", { "old error" }) { started.complete(Unit); try { awaitCancellation() } finally { stopped.complete(Unit) } }
        started.await()
        clone.generate("empty", { it.message.orEmpty() }) { throw java.io.IOException("network unavailable") }
        yield()
        assertEquals("network unavailable", clone.message)
        assertTrue(preset.running)
        assertEquals("quiet", preset.text)
        form.cancel()
        stopped.await()
        assertFalse(preset.running)
        assertEquals("just like the sample", clone.text)
        assertNull(clone.message)
        assertNull(preset.message)
    }
}
