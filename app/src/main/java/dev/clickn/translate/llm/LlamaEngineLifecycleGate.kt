package dev.clickn.translate.llm

import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

internal class LlamaEngineLifecycleGate {
    private val session = Mutex()

    suspend fun <T> withSession(action: suspend () -> T): T {
        val caller = currentCoroutineContext()
        return session.withLock {
            // The mutex fast path can succeed without suspending even after cancellation.
            caller.ensureActive()
            action().also { caller.ensureActive() }
        }
    }
}
