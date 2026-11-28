package dev.clickn.translate.translate

import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeout

internal object MlKitModelDownloadPolicy {
    fun timeoutMillis(timeoutSeconds: Int): Long = timeoutSeconds.coerceIn(5, 120) * 1_000L

    suspend fun <T> awaitDownload(timeoutSeconds: Int, download: suspend () -> T): T {
        currentCoroutineContext().ensureActive()
        return withTimeout(timeoutMillis(timeoutSeconds)) {
            ensureActive()
            download()
        }
    }
}
