package dev.clickn.translate.overlay

import java.util.concurrent.atomic.AtomicLong
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Serialize one overlay property without queuing obsolete positions behind a slow write. */
internal class LatestOverlayWrite(private val scope: CoroutineScope) {
    private val lock = Mutex()
    private val revision = AtomicLong()

    fun submit(save: suspend () -> Unit) {
        val requested = revision.incrementAndGet()
        scope.launch {
            lock.withLock {
                if (requested == revision.get()) save()
            }
        }
    }
}
