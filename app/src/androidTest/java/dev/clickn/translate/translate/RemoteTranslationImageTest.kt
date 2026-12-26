package dev.clickn.translate.translate

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.OpenAiRequestOptions
import dev.clickn.translate.data.RemoteImageDetail
import dev.clickn.translate.data.RuntimeTranslationPromptContext
import dev.clickn.translate.data.RuntimeTranslationVisualContext
import dev.clickn.translate.data.RuntimeVisualTextItem
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RemoteTranslationImageTest {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private val marker = "c3ludGhldGljLXNjcmVlbg=="
    private val image = RuntimeTranslationVisualContext("image/jpeg", marker, 10, 10, 16, "test-only",
        listOf(RuntimeVisualTextItem(1, "hello", 0, 0, 900, 900)), combineIntoSingleOutput = false)

    @Test fun openAiIgnoresPreparedImagesWhenSharingIsOff() = runBlocking {
        checkRequests(TranslatorEngine.OPENAI, enabled = false)
    }

    @Test fun anthropicIgnoresPreparedImagesWhenSharingIsOff() = runBlocking {
        checkRequests(TranslatorEngine.ANTHROPIC, enabled = false)
    }

    @Test fun omittingImageDetailPreservesEnabledPageAndDictionaryImages() = runBlocking {
        checkRequests(TranslatorEngine.OPENAI, enabled = true)
        checkRequests(TranslatorEngine.ANTHROPIC, enabled = true)
    }

    @Test fun preparedImagesCannotFollowASakuraFallbackToOpenAi() = runBlocking {
        checkRequests(TranslatorEngine.OPENAI, enabled = true, selected = TranslatorEngine.LOCAL_SAKURA)
    }

    @Test fun openAiImagesCannotBeReusedByAnthropic() = runBlocking {
        checkRequests(TranslatorEngine.ANTHROPIC, enabled = true, selected = TranslatorEngine.OPENAI)
    }

    private suspend fun checkRequests(engine: TranslatorEngine, enabled: Boolean, selected: TranslatorEngine = engine) {
        val anthropic = engine == TranslatorEngine.ANTHROPIC
        val bodies = mutableListOf<JsonObject>()
        var reply = "bonjour"
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            val buffer = Buffer()
            checkNotNull(request.body).writeTo(buffer)
            bodies.add(json.parseToJsonElement(buffer.readUtf8()).jsonObject)
            val text = JsonPrimitive(reply)
            val response = if (anthropic)
                """{"content":[{"type":"text","text":$text}],"stop_reason":"end_turn"}"""
            else """{"choices":[{"message":{"role":"assistant","content":$text},"finish_reason":"stop"}]}"""
            Response.Builder().protocol(Protocol.HTTP_1_1).request(request).code(200).message("OK")
                .body(response.toResponseBody("application/json".toMediaType())).build()
        }.build()
        try {
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val diagnostics = RuntimePerformanceDiagnostics(LogRepository())
            val translator: Translator = if (anthropic) AnthropicTranslator(context, client, json, TranslationCache(), diagnostics)
                else OpenAiTranslator(context, client, json, TranslationCache(), diagnostics)
            val settings = Settings(
                sourceLang = "en", targetLang = "fr", translatorEngine = selected,
                baseUrl = "https://translation.invalid/v1", anthropicBaseUrl = "https://translation.invalid/v1",
                apiKey = "fixture", anthropicApiKey = "fixture", model = "fixture", anthropicModel = "fixture",
                retryFailedTranslation = false, streamingTranslate = false,
                runtimeTranslationVisualContext = image,
                openAiRequestOptions = OpenAiRequestOptions(sendScreenImage = enabled, imageDetail = RemoteImageDetail.OMIT),
            )
            assertEquals("bonjour", translator.translate("hello", settings))
            reply = """{"definitions":["bonjour"]}"""
            assertEquals(listOf("bonjour"), translator.translateWord("hello", settings)?.definitions)
            assertEquals(listOf("bonjour"), translator.translateWordCompact("hello", settings)?.definitions)
            val allowed = enabled && engine == selected
            val rows = """[{"id":1,"translation":"bonjour"}]"""
            reply = if (allowed) """{"ordered_ids":[1],"ocr_corrections":[],"translations":$rows}"""
                else """{"translations":$rows}"""
            val page = settings.copy(runtimeTranslationPromptContext = RuntimeTranslationPromptContext(currentPage = listOf("hello")))
            assertEquals(listOf("bonjour"), translator.translateBatch(listOf("hello"), page))
            for ((index, body) in bodies.withIndex()) {
                // Anthropic only uses images for page translation and word lookup.
                val sendImage = allowed && (!anthropic || index != 0)
                val label = "$engine request $index"
                assertEquals(label, sendImage, marker in body.toString())
                assertEquals(label, allowed && index == 3, "Visual page translation contract" in body.toString())
                if (sendImage && !anthropic) {
                    val parts = body.getValue("messages").jsonArray.last().jsonObject.getValue("content").jsonArray
                    val url = parts.last().jsonObject.getValue("image_url").jsonObject
                    assertEquals(label, "data:image/jpeg;base64,$marker", url.getValue("url").jsonPrimitive.content)
                    assertFalse(label, "detail" in url)
                }
            }
            assertEquals(engine.name, 4, bodies.size)
            assertEquals(allowed, translator.handlesTranslationFailureRetry(settings))
        } finally {
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdownNow()
        }
    }
}
