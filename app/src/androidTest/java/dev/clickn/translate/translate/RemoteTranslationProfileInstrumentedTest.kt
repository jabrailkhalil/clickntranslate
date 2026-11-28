package dev.clickn.translate.translate

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.Settings
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import kotlinx.coroutines.flow.last
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RemoteTranslationProfileInstrumentedTest {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }

    @Test
    fun bothProvidersKeepFullAndStreamedTranslationsWithinTheActiveEndpointAndAccount() = runBlocking {
        for (anthropic in listOf(false, true)) for (streaming in listOf(false, true)) {
            var calls = 0
            var complete = true
            val http = OkHttpClient.Builder().addInterceptor { chain ->
                val request = chain.request()
                calls++
                val payload = Buffer().also { requireNotNull(request.body).writeTo(it) }.readUtf8()
                val stream = json.parseToJsonElement(payload).jsonObject["stream"]?.jsonPrimitive?.booleanOrNull == true
                val content = "answer-" + calls
                val stop = if (anthropic) { if (complete) "end_turn" else "max_tokens" } else { if (complete) "stop" else "length" }
                val text = when {
                    anthropic && stream -> listOf(
                        """{"type":"content_block_delta","delta":{"type":"text_delta","text":"$content"}}""",
                        """{"type":"message_delta","delta":{"stop_reason":"$stop"}}""",
                        """{"type":"message_stop"}""",
                    ).joinToString("\n\n", postfix = "\n\n") { "data: " + it }
                    stream -> listOf("""{"choices":[{"delta":{"content":"$content"}}]}""",
                        """{"choices":[{"delta":{},"finish_reason":"$stop"}]}""", "[DONE]").joinToString("\n\n", postfix = "\n\n") { "data: " + it }
                    anthropic -> """{"content":[{"type":"text","text":"$content"}],"stop_reason":"$stop"}"""
                    else -> """{"choices":[{"message":{"role":"assistant","content":"$content"},"finish_reason":"$stop"}]}"""
                }
                val mime = if (stream) "text/event-stream" else "application/json"
                Response.Builder().protocol(Protocol.HTTP_1_1).request(request).code(200).message("OK")
                    .body(text.toResponseBody(mime.toMediaType())).build()
            }.build()
            try {
                val context = InstrumentationRegistry.getInstrumentation().targetContext
                val diagnostics = RuntimePerformanceDiagnostics(LogRepository())
                val translator: Translator = if (anthropic) AnthropicTranslator(context, http, json, TranslationCache(), diagnostics)
                    else OpenAiTranslator(context, http, json, TranslationCache(), diagnostics)
                val first = Settings(baseUrl = "https://old.invalid/v1", anthropicBaseUrl = "https://old.invalid/v1",
                    apiKey = "local-a", anthropicApiKey = "local-a", model = "same", anthropicModel = "same",
                    retryFailedTranslation = false, streamingTranslate = streaming)
                val second = first.copy(baseUrl = "https://new.invalid/v1", anthropicBaseUrl = "https://new.invalid/v1")
                val third = second.copy(apiKey = "local-b", anthropicApiKey = "local-b")
                suspend fun ask(settings: Settings, source: String = "same phrase") = if (streaming) translator.translateStream(source, settings).last()
                    else translator.translate(source, settings)
                assertEquals(listOf("answer-1","answer-2","answer-3","answer-3","answer-1"),
                    listOf(first, second, third, third, first).map { ask(it) })
                complete = false
                repeat(2) { assertTrue(runCatching { ask(third, "other phrase") }.exceptionOrNull() is TranslationException) }
                complete = true
                assertEquals("answer-6", ask(third, "other phrase"))
                assertEquals("answer-6", ask(third, "other phrase"))
                assertEquals(6, calls)
            } finally {
                http.connectionPool.evictAll()
                http.dispatcher.executorService.shutdownNow()
            }
        }
    }
}
