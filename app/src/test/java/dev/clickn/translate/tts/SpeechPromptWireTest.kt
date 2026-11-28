package dev.clickn.translate.tts

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test

class SpeechPromptWireTest {
    @Test fun requestKeepsSignedQueryAndReadsTextBlocksWithoutBillingTwice() = runBlocking {
        var calls = 0
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("/custom/chat/completions", request.url.encodedPath)
            assertEquals("x+y", request.url.queryParameter("key"))
            assertEquals("Bearer test", request.header("Authorization"))
            assertTrue(request.body!!.isOneShot())
            calls++
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body("""{"choices":[{"message":{"content":[{"type":"text","text":"First "},{"type":"text","text":"line."}]}}]}""".toResponseBody()).build()
        }.build()
        try {
            val settings = Settings(baseUrl = "http://localhost/custom/?key=x%2By", apiKey = "test", model = "voice")
            assertEquals("First line.", VoiceDesignPromptGenerator(client, Json).generate("low register", settings, "en"))
            assertEquals(1, calls)
        } finally { client.dispatcher.executorService.shutdown() }
    }

    @Test fun supplementaryTextIsNeverCutInHalfAtTheCharacterLimit() {
        val prefix = "a".repeat(1199)
        assertEquals(prefix, normalizeVoiceDesignPrompt(prefix + "🚀end"))
        assertEquals("Line", normalizeMimoStyleInstruction("```plaintext\r\nLine\r\n```"))
    }
}
