package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import dev.clickn.translate.translate.TestResult
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import java.util.concurrent.Executors
import org.junit.Assert.*
import org.junit.Test

class EditorModelOperationsTest {
    @Test fun explicitEmptyCredentialsStayEmptyDuringConnectionTest() = runBlocking {
        val persisted = Settings(volcAccessKeyId = "old-account", tencentSecretKey = "old-secret", apiTimeoutSeconds = 25)
        val draft = persisted.copy(volcAccessKeyId = " ", tencentSecretKey = "", apiTimeoutSeconds = 550)
        var calls = 0
        val result = testEditorConnection(draft) {
            calls++
            assertEquals("", it.volcAccessKeyId)
            assertEquals("", it.tencentSecretKey)
            assertEquals(300, it.apiTimeoutSeconds)
            TestResult(false, "missing key")
        }
        assertFalse(result.success)
        assertEquals(1, calls)
        assertEquals("old-account", persisted.volcAccessKeyId)
    }

    @Test fun modelFileWorkDoesNotBlockTheCallingUiThread() = runBlocking {
        Executors.newSingleThreadExecutor { runnable -> Thread(runnable, "test-ui-thread") }.asCoroutineDispatcher().use { ui ->
            val actual = withContext(ui) { editModelFiles { Thread.currentThread().name } }
            assertNotEquals("test-ui-thread", actual)
        }
    }
}
