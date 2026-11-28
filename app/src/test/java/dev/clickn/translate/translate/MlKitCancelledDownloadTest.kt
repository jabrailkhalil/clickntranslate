package dev.clickn.translate.translate

import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertFalse
import org.junit.Test

class MlKitCancelledDownloadTest {
    @Test
    fun anAlreadyCancelledRequestDoesNotLaunchAnExternalDownload() = runBlocking {
        var started = false
        val task = launch {
            coroutineContext[Job]!!.cancel()
            MlKitModelDownloadPolicy.awaitDownload(30) { started = true }
        }
        task.join()
        assertFalse(started)
    }
}
