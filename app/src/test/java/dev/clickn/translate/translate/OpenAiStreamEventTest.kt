// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Test

class OpenAiStreamEventTest {
    private val json = Json { ignoreUnknownKeys = true }

    @Test
    fun parseLine_tableDriven_distinguishesContentKeepAliveCompletionAndMalformedData() {
        data class Case(
            val name: String,
            val line: String,
            val expected: OpenAiStreamEvent,
        )

        listOf(
            Case("blank separator", "", OpenAiStreamEvent.Ignore),
            Case("SSE keep alive", ": keep-alive", OpenAiStreamEvent.KeepAlive),
            Case("event metadata", "event: message", OpenAiStreamEvent.Ignore),
            Case("done marker", "data: [DONE]", OpenAiStreamEvent.Done),
            Case(
                "role-only valid data",
                """data: {"choices":[{"delta":{"role":"assistant","content":""},"finish_reason":null}]}""",
                OpenAiStreamEvent.Data(content = "", finishReason = null),
            ),
            Case(
                "content data",
                """data:{"choices":[{"delta":{"content":"译文"},"finish_reason":null}]}""",
                OpenAiStreamEvent.Data(content = "译文", finishReason = null),
            ),
            Case(
                "finish reason without content",
                """data: {"choices":[{"delta":{"content":""},"finish_reason":"stop"}]}""",
                OpenAiStreamEvent.Data(content = "", finishReason = "stop"),
            ),
            Case(
                "usage-only valid data",
                """data: {"choices":[],"usage":{"prompt_tokens":7,"completion_tokens":5,"total_tokens":12}}""",
                OpenAiStreamEvent.Data(
                    content = "",
                    finishReason = null,
                    usage = ChatUsage(promptTokens = 7, completionTokens = 5, totalTokens = 12),
                ),
            ),
            Case("malformed data", "data: not-json", OpenAiStreamEvent.Malformed("not-json")),
        ).forEach { case ->
            assertEquals(case.name, case.expected, parseOpenAiStreamLine(case.line, json))
        }
    }

    @Test
    fun incompleteProviderResponsesExposeTheSameReasonForStreamingAndCompleteMessages() {
        for (reason in listOf("length", "content_filter", "tool_calls", "function_call")) {
            val content = """{"role":"assistant","content":"draft"}"""
            val reply = """{"choices":[{"message":$content,"finish_reason":"$reason"}]}"""
            val chunk = """data: {"choices":[{"delta":$content,"finish_reason":"$reason"}]}"""
            val expected = "Translation incomplete ($reason)"
            assertEquals(expected, org.junit.Assert.assertThrows(TranslationException::class.java) {
                json.decodeFromString<ChatResponse>(reply)
            }.message)
            assertEquals(expected, org.junit.Assert.assertThrows(TranslationException::class.java) {
                parseOpenAiStreamLine(chunk, json)
            }.message)
        }
    }

    @Test
    fun refusalAndErrorEventsAreNotTreatedAsEmptyChunks() {
        val refusal = """data: {"choices":[{"delta":{"content":"draft","refusal":"denied"}}]}"""
        val error = """data: {"error":{"message":"busy"}}"""
        assertEquals("Translation incomplete (refusal)", org.junit.Assert.assertThrows(TranslationException::class.java) {
            parseOpenAiStreamLine(refusal, json)
        }.message)
        assertEquals("busy", org.junit.Assert.assertThrows(TranslationException::class.java) {
            parseOpenAiStreamLine(error, json)
        }.message)
    }
}
