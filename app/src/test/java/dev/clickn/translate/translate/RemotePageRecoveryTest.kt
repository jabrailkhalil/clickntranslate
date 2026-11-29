package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import java.io.InterruptedIOException
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class RemotePageRecoveryTest {
    @Test fun transportFailureDoesNotRetranslateOrReemitCompletedGroups() = runBlocking {
        val single = mutableListOf<String>()
        val reported = mutableListOf<Int>()
        val result = translateRemotePage(listOf("first", "second"), Settings().copy(retryFailedTranslation = true),
            Json, "fixture", "remote-page-recovery/1", { reported += it.index },
            { text, _ -> single += text; "fallback" }) { attempt ->
            when (attempt.activeIndexes) {
                listOf(0) -> """{"translations":[{"id":1,"translation":"good"}]}"""
                listOf(1) -> throw InterruptedIOException()
                else -> "{}"
            }
        }
        assertEquals(listOf("good", "fallback"), result)
        assertEquals(listOf("second"), single)
        assertEquals(listOf(0, 1), reported)
    }

    @Test fun consumerExceptionDoesNotStartFallbackCalls() = runBlocking {
        val problem = IllegalStateException("view closed")
        val received = runCatching {
            translateRemotePage(listOf("first"), Settings().copy(retryFailedTranslation = true),
                Json, "fixture", "remote-page-recovery/2", { throw problem }, { _, _ -> error("extra provider call") }) {
                """{"translations":[{"id":1,"translation":"good"}]}"""
            }
        }
        assertSame(problem, received.exceptionOrNull())
    }
}
