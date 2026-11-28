package dev.clickn.translate.llm

import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertFalse
import org.junit.Test

class LlamaSessionCancellationTest {
    @Test
    fun aCancelledCallerCannotEnterAnUncontendedNativeSession() = runBlocking {
        var entered = false
        val task = launch {
            coroutineContext[Job]!!.cancel()
            LlamaEngineLifecycleGate().withSession { entered = true }
        }
        task.join()
        assertFalse(entered)
    }
}
