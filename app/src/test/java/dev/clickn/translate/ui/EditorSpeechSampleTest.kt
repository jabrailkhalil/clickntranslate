package dev.clickn.translate.ui

import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class EditorSpeechSampleTest {
    @Test fun switchingProvidersDuringAPendingSamplePreventsLateSuccessFromReplacingFeedback() = runBlocking {
        var stops = 0
        val sample = EditorSpeechSample(this) { stops++ }
        val started = CompletableDeferred<Unit>()
        val late = CompletableDeferred<Unit>()
        sample.play("old sample", { "old error" }) {
            started.complete(Unit)
            withContext(NonCancellable) { late.await() }
        }
        started.await()
        assertTrue(sample.running)
        sample.reset()
        assertFalse(sample.running)
        sample.play("new sample", { it.message.orEmpty() }) { throw java.io.IOException("current error") }
        yield()
        assertFalse(sample.succeeded)
        assertEquals("current error", sample.message)
        late.complete(Unit)
        yield()
        assertFalse(sample.running)
        assertEquals("current error", sample.message)
        assertTrue(stops >= 2)
    }

    @Test fun cancellingAnExportDoesNotBecomeAUserVisibleArchiveFailure() = runBlocking {
        val waiting = CompletableDeferred<Unit>()
        var rendered = false
        val caller = launch {
            editorAttempt<String> { waiting.complete(Unit); awaitCancellation() }
            rendered = true
        }
        waiting.await()
        caller.cancelAndJoin()
        assertFalse(rendered)
        assertEquals("saved", editorAttempt { "saved" }.getOrThrow())
        assertEquals("unreadable", editorAttempt<String> { throw java.io.IOException("unreadable") }.exceptionOrNull()?.message)
    }
}
