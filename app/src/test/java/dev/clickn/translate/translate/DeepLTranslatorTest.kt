// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import android.content.Context
import android.content.ContextWrapper
import dev.clickn.translate.data.DeeplProtocol
import dev.clickn.translate.data.Settings
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.FormBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DeepLTranslatorTest {
    private val translator = DeepLTranslator(
        appContext = TestContext(),
        client = OkHttpClient(),
        json = Json { ignoreUnknownKeys = true },
        cache = TranslationCache(),
    )

    @Test
    fun testConnection_invalidInputReturnsFailureInsteadOfThrowing() = runBlocking {
        val cases = listOf(
            Settings(
                deeplProtocol = DeeplProtocol.OFFICIAL,
                deeplApiKey = "key\u3000with-full-width-space",
            ),
            Settings(
                deeplProtocol = DeeplProtocol.DEEPLX,
                deeplBaseUrl = "https://invalid host.example",
            ),
        )

        cases.forEach { settings ->
            val result = translator.testConnection(settings)

            assertFalse(settings.toString(), result.success)
            assertTrue(settings.toString(), result.message.isNotBlank())
        }
    }

    @Test
    fun officialBatchFitsEncodedBodyBudgetAndRestoresEveryPosition() = runBlocking {
        val byteLimit = 128 * 1024L
        val requestSizes = mutableListOf<Long>()
        val settings = Settings(deeplProtocol = DeeplProtocol.OFFICIAL, deeplApiKey = "fixture",
            sourceLang = "de", targetLang = "en")
        val sources = List(42) { index ->
            when {
                index % 7 == 0 -> " "
                index % 5 == 0 -> "повтор".repeat(100)
                else -> " $index " + "漢Я &<>".repeat(260) + "!"
            }
        }
        withFixture({ request ->
            val form = request.body as FormBody
            requestSizes += form.contentLength()
            val reply = buildJsonObject {
                putJsonArray("translations") {
                    for (index in 0 until form.size) if (form.name(index) == "text") {
                        addJsonObject { put("text", "result " + form.value(index)) }
                    }
                }
            }
            if (form.contentLength() <= byteLimit) 200 to reply.toString() else 413 to """{"message":"too large"}"""
        }) { translator ->
            assertEquals(sources.map { if (it.isBlank()) null else "result " + it.trim() },
                translator.translateBatch(sources, settings))
            assertTrue("the complete page requires multiple requests", requestSizes.size > 1)
            assertTrue("every encoded request fits", requestSizes.all { it <= byteLimit })
        }
    }

    @Test
    fun officialSingleHandlesTheExactLimitAndReassemblesOversizedUnicodeText() = runBlocking {
        val limit = 128 * 1024L
        val settings = Settings(deeplProtocol = DeeplProtocol.OFFICIAL, deeplApiKey = "fixture",
            sourceLang = "de", targetLang = "en")
        val fixedSize = FormBody.Builder().add("text", "").add("target_lang", "EN-US")
            .add("source_lang", "DE").build().contentLength()
        val exact = "a".repeat((limit - fixedSize).toInt())
        val unicode = "一句話。\n\n".repeat(7_200) + "emoji 😀 end"
        val sizes = mutableListOf<Long>()
        withFixture({ request ->
            val form = request.body as FormBody
            sizes += form.contentLength()
            val response = buildJsonObject {
                putJsonArray("translations") {
                    for (index in 0 until form.size) if (form.name(index) == "text") {
                        addJsonObject { put("text", form.value(index)) }
                    }
                }
            }
            if (sizes.last() <= limit) 200 to response.toString() else 413 to """{"message":"too large"}"""
        }) { translator ->
            assertEquals(exact, translator.translate(exact, settings))
            assertEquals(listOf(limit), sizes)
            sizes.clear()
            assertEquals(exact + "b", translator.translate(exact + "b", settings))
            assertEquals(2, sizes.size)
            sizes.clear()
            assertEquals(listOf(null, unicode), translator.translateBatch(listOf(" ", unicode), settings))
            assertTrue(sizes.size > 1 && sizes.all { it <= limit })
            sizes.clear()
            assertEquals(unicode, translator.translate(unicode, settings))
            assertTrue(sizes.isEmpty())
        }
    }

    @Test
    fun cacheSeparatesSourceLanguageAndCustomProfile() = runBlocking {
        val official = Settings(deeplProtocol = DeeplProtocol.OFFICIAL, deeplApiKey = "fixture",
            sourceLang = "de", targetLang = "fr")
        val english = official.copy(sourceLang = "en")
        val custom = english.copy(deeplProtocol = DeeplProtocol.DEEPLX, deeplBaseUrl = "https://first.example/p?group=1")
        val urls = mutableListOf<String>()
        withFixture({ request ->
            urls += request.url.toString()
            val form = request.body as? FormBody
            if (form == null) {
                val label = listOfNotNull(request.url.host, request.header("Authorization")).joinToString("/")
                200 to buildJsonObject { put("data", label) }.toString()
            } else {
                val source = (0 until form.size).single { form.name(it) == "source_lang" }
                200 to buildJsonObject { putJsonArray("translations") { addJsonObject { put("text", form.value(source)) } } }.toString()
            }
        }) { translator ->
            assertEquals("DE", translator.translate("Gift", official))
            assertEquals("EN", translator.translate("Gift", english))
            assertEquals("EN", translator.translate("Gift", english))
            assertEquals("first.example", translator.translate("Gift", custom))
            assertEquals("second.example", translator.translate("Gift", custom.copy(deeplBaseUrl = "https://second.example/t")))
            val account = custom.copy(deeplCustomToken = "session-one", deeplBearerAuth = true)
            assertEquals("first.example/Bearer session-one", translator.translate("Gift", account))
            assertEquals(listOf("first.example/Bearer session-two"), translator.translateBatch(listOf("Gift"),
                account.copy(deeplCustomToken = "session-two")))
            assertEquals("first.example/Bearer session-one", translator.translate("Gift", account))
            val free = "https://api-free.deepl.com/v2/translate"
            val first = "https://first.example/p/translate?group=1"
            assertEquals(listOf(free, free, first, "https://second.example/t/translate", first, first), urls)
        }
    }

    private suspend fun withFixture(
        reply: (Request) -> Pair<Int, String>,
        exercise: suspend (DeepLTranslator) -> Unit,
    ) {
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            val (status, text) = reply(chain.request())
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(status).message("fixture").body(text.toResponseBody()).build()
        }.build()
        try {
            exercise(DeepLTranslator(TestContext(), http, Json { ignoreUnknownKeys = true }, TranslationCache()))
        } finally {
            http.dispatcher.executorService.shutdown()
            http.connectionPool.evictAll()
        }
    }

    private class TestContext : ContextWrapper(null) {
        override fun getApplicationContext(): Context = this
    }
}
