package dev.clickn.translate.translate

import dev.clickn.translate.data.OpenAiRequestOptions
import dev.clickn.translate.data.RuntimeDialogueTurn
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Test

class RemoteMessageCacheFingerprintTest {
    @Test
    fun oneHistoryMessageContainingSeparatorsCannotAliasTwoTurns() {
        val packed = listOf(RuntimeDialogueTurn("one\u001dassistant\u001ctwo\u001duser\u001cthree", "four"))
        val independent = listOf(RuntimeDialogueTurn("one", "two"), RuntimeDialogueTurn("three", "four"))
        val a = request(packed)
        val b = request(independent)
        assertEquals(2, a.conversationMessages.size)
        assertEquals(4, b.conversationMessages.size)
        assertNotEquals(a.cacheFingerprint, b.cacheFingerprint)
        assertEquals(a.cacheFingerprint, request(packed).cacheFingerprint)
        assertFalse(a.cacheFingerprint.contains("assistant"))
    }

    private fun request(history: List<RuntimeDialogueTurn>): ResolvedOpenAiRequest =
        OpenAiRequestPolicy.resolve(
            text = "bank", systemPromptTemplate = "Translate.", sourceDisplay = "English", targetDisplay = "Russian",
            runtimeContext = "", options = OpenAiRequestOptions(userMessageTemplate = "{text}", systemPromptSuffix = ""),
            networkRequestTimeoutSeconds = 30, conversationHistory = history,
        )
}
