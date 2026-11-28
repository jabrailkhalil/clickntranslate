package dev.clickn.translate.ui

import dev.clickn.translate.data.AutoOcrSettings
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async
import kotlinx.coroutines.sync.Mutex

/** Register writes in tap order, including when several callbacks arrive in a single frame. */
internal class AutoOcrSettingsSaver(
    private val scope: CoroutineScope,
    private val write: suspend (AutoOcrSettings) -> Unit,
) {
    private val writes = Mutex()

    fun save(value: AutoOcrSettings): Deferred<AutoOcrSettings> = scope.async(start = CoroutineStart.UNDISPATCHED) {
        writes.lock()
        try {
            val persisted = value.normalized()
            write(persisted)
            persisted
        } finally {
            writes.unlock()
        }
    }
}
