package dev.clickn.translate.translate

import android.content.ContextWrapper
import dev.clickn.translate.data.Settings
import dev.clickn.translate.util.TencentSigner
import java.security.MessageDigest
import java.time.Instant
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.*
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.After
import org.junit.Assert.*
import org.junit.Test

class ProviderCompatibilityTest {
    private val clients = mutableListOf<OkHttpClient>()

    @After fun closeClients() {
        clients.forEach {
            it.dispatcher.executorService.shutdown()
            it.connectionPool.evictAll()
        }
    }

    private fun http(reply: (Request) -> Pair<Int, String>): OkHttpClient =
        OkHttpClient.Builder().addInterceptor { chain ->
            val (status, json) = reply(chain.request())
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(status).message("fixture").body(json.toResponseBody()).build()
        }.build().also(clients::add)

    @Test fun tencentSignsTheSameBytesAsTheIndependentReferenceVector() {
        val payload = "{\"SourceText\":\"A😀e\u0301\\n<>&\\\"你好\",\"Source\":\"en\",\"Target\":\"zh\"}"
        val headers = TencentSigner.signTc3(
            "FAKE_RESEARCH_ID_NEVER_VALID", "FAKE_RESEARCH_SECRET_NEVER_VALID", "mps", "mps.tencentcloudapi.com",
            "", "TextTranslation", "2019-06-12", payload, 1551113065L,
        )
        assertEquals("TC3-HMAC-SHA256 Credential=FAKE_RESEARCH_ID_NEVER_VALID/2019-02-25/mps/tc3_request, " +
            "SignedHeaders=content-type;host;x-tc-action, Signature=7460df27ddb287f5ea3421929b678ab2b0f46ad0d0b84070bf2c32b3f1dba949",
            headers["Authorization"])
        assertEquals("1551113065", headers["X-TC-Timestamp"])
        assertEquals("TextTranslation", headers["X-TC-Action"])
        assertEquals("", headers["X-TC-Region"])
    }

    @Test fun tencentIsolatesProfilesAndChecksTheCurrentCredentialsBeforeShowingBalance() = runBlocking {
        var revoked = false
        var account = "first"
        val actions = mutableListOf<String>()
        val mock = http { request ->
            val action = request.header("X-TC-Action").orEmpty()
            actions += action
            when {
                action == "DescribeAccountBalance" -> 200 to """{"Response":{"RealBalance":1234.0}}"""
                revoked -> 403 to """{"Response":{"Error":{"Code":"AuthFailure","Message":"revoked"}}}"""
                else -> {
                    val payload = Buffer().also { request.body!!.writeTo(it) }.readUtf8()
                    val from = Json.parseToJsonElement(payload).jsonObject.getValue("Source").jsonPrimitive.content
                    200 to buildJsonObject {
                        putJsonObject("Response") { putJsonArray("TargetTextList") { add("$from/$account") } }
                    }.toString()
                }
            }
        }
        val settings = Settings(tencentSecretId = "first", tencentSecretKey = "fixture", sourceLang = "de", targetLang = "fr")
        val translator = TencentTranslator(ContextWrapper(null), mock, Json { ignoreUnknownKeys = true }, TranslationCache())
        assertEquals("de/first", translator.translate("Gift", settings))
        assertEquals("en/first", translator.translate("Gift", settings.copy(sourceLang = "en")))
        assertEquals("de/first", translator.translate("Gift", settings))
        account = "second"
        assertEquals("de/second", translator.translate("Gift", settings.copy(tencentSecretId = "second")))
        assertEquals(3, actions.size)

        val initial = translator.testConnection(settings)
        assertTrue(initial.message, initial.success)
        assertTrue(initial.message, initial.message.contains("¥" + "%.2f".format(12.34)))
        revoked = true
        val checkedAgain = translator.testConnection(settings)
        assertFalse(checkedAgain.message, checkedAgain.success)
        assertTrue(checkedAgain.message, checkedAgain.message.contains("403"))
        assertEquals(listOf("TextTranslateBatch", "DescribeAccountBalance", "TextTranslateBatch"), actions.drop(3))
    }

    @Test fun tencentKeepsLongBlocksIntactAcrossRequestsAndBatchesDuplicateRowsOnce() = runBlocking {
        val submitted = mutableListOf<String>()
        val mock = http { request ->
            val payload = Buffer().also { request.body!!.writeTo(it) }.readUtf8()
            val texts = Json.parseToJsonElement(payload).jsonObject.getValue("SourceTextList").jsonArray.map { it.jsonPrimitive.content }
            assertTrue(texts.sumOf(String::length) <= 2_000)
            assertTrue(texts.all { value -> Charsets.UTF_8.newEncoder().canEncode(value) })
            submitted.addAll(texts)
            200 to buildJsonObject {
                putJsonObject("Response") { putJsonArray("TargetTextList") { texts.forEach { add(it) } } }
            }.toString()
        }
        val translator = TencentTranslator(ContextWrapper(null), mock, Json { ignoreUnknownKeys = true }, TranslationCache())
        val settings = Settings(tencentSecretId = "id", tencentSecretKey = "fixture", sourceLang = "en", targetLang = "ja")
        val long = "a".repeat(1_999) + "😀" + "слово。\n".repeat(580) + "end"
        val inputs = listOf("same", " ", long, " same ", long)
        assertEquals(listOf("same", null, long, "same", long), translator.translateBatch(inputs, settings))
        assertEquals(1, submitted.count { it == "same" })
        assertTrue(submitted.size >= 4)
        val previousCalls = submitted.size
        assertEquals(long, translator.translate(long, settings))
        assertEquals(previousCalls, submitted.size)
    }

    @Test fun volcRegionTimestampPayloadAndContentTypeMatchTheWireSignature() {
        val body = buildJsonObject { put("TargetLanguage", "ru"); put("TextList", buildJsonArray { add("one"); add("два") }) }
        val settings = Settings(volcAccessKeyId = "sample", volcSecretAccessKey = "not-an-account-secret", volcRegion = "test-region")
        val request = VolcTranslateRequest.create(body, settings, Instant.parse("2024-01-01T00:00:00Z"))
        assertEquals("20240101T000000Z", request.header("X-Date"))
        assertEquals("307401acfb12031f744aeed7d10873369c4fe00651bc4650d02c5ee2780144f9", request.header("X-Content-Sha256"))
        assertEquals("application/json", request.body!!.contentType().toString())
        assertEquals("HMAC-SHA256 Credential=sample/20240101/test-region/translate/request, " +
            "SignedHeaders=content-type;host;x-content-sha256;x-date, Signature=0e021739828fe2b431fbdb65b43926fb2ab7bd9da3c03d434379e5d8ca11a90e",
            request.header("Authorization"))
    }

    @Test fun baiduSignsTheSubmittedQuerySplitsLargeOcrBlocksAndIsolatesSourceLanguages() = runBlocking {
        val count = AtomicInteger()
        val sources = mutableListOf<String>()
        val mock = http { request ->
            count.incrementAndGet()
            val form = request.body as FormBody
            val fields = (0 until form.size).associate { form.name(it) to form.value(it) }
            val q = fields.getValue("q")
            assertTrue(q.toByteArray().size <= BaiduFanyiBatchPolicy.MAX_QUERY_BYTES)
            assertEquals("spa", fields["to"])
            sources += fields.getValue("from")
            val toSign = fields.getValue("appid") + q + fields.getValue("salt") + "fixture-secret"
            assertEquals(MessageDigest.getInstance("MD5").digest(toSign.toByteArray()).joinToString("") { "%02x".format(it) }, fields["sign"])
            200 to buildJsonObject {
                put("trans_result", buildJsonArray { q.lines().forEach { add(buildJsonObject { put("dst", it) }) } })
            }.toString()
        }
        val engine = BaiduFanyiTranslator(mock, Json, TranslationCache())
        val long = "أهلاً 😀 ".repeat(600).trim()
        val settings = Settings(baiduFanyiAppId = "fixture", baiduFanyiSecretKey = "fixture-secret", sourceLang = "en", targetLang = "es")
        assertEquals(listOf("first line", null, long, "first line"), engine.translateBatch(listOf("first\n line", "  ", long, "first\n line"), settings))
        val first = count.get()
        assertTrue(first >= 2)
        assertEquals(long, engine.translate(long, settings))
        assertEquals(first, count.get())
        assertEquals("first line", engine.translate("first\n line", settings.copy(sourceLang = "fr")))
        assertEquals(first + 1, count.get())
        assertEquals("fra", sources.last())
    }

    @Test fun volcRetainsBatchOrderRejectsIncompleteRepliesAndReportsTheProviderError() = runBlocking {
        var mode = "short"
        val count = AtomicInteger()
        val mock = http { request ->
            count.incrementAndGet()
            val body = Buffer().also { request.body!!.writeTo(it) }.readUtf8()
            val input = Json.parseToJsonElement(body).jsonObject.getValue("TextList").jsonArray
            val entries = input.map { it.jsonPrimitive.content }
            when (mode) {
                "error" -> 403 to """{"ResponseMetadata":{"Error":{"Code":"Denied","Message":"Example detail"}}}"""
                else -> 200 to buildJsonObject {
                    put("TranslationList", buildJsonArray {
                        (if (mode == "short") entries.dropLast(1) else entries).forEach { text ->
                            add(buildJsonObject { put("Translation", "T:$text") })
                        }
                    })
                }.toString()
            }
        }
        val engine = VolcTranslator(mock, Json, TranslationCache())
        val config = Settings(volcAccessKeyId = "fixture", volcSecretAccessKey = "fixture-secret", targetLang = "ru")
        val input = listOf("a", "", "b", "a")
        assertTrue(runCatching { engine.translateBatch(input, config) }.exceptionOrNull() is TranslationException)
        mode = "complete"
        assertEquals(listOf("T:a", null, "T:b", "T:a"), engine.translateBatch(input, config))
        assertEquals("T:b", engine.translate("b", config))
        assertEquals(2, count.get())
        mode = "error"
        val result = engine.testConnection(config)
        assertFalse(result.success)
        assertTrue(result.message.contains("Denied") && result.message.contains("Example detail"))
    }
}
