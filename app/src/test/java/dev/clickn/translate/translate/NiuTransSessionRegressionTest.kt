package dev.clickn.translate.translate

import dev.clickn.translate.data.NiuTransMode
import dev.clickn.translate.data.Settings
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NiuTransSessionRegressionTest {
    @Test
    fun changingCredentialsRequeriesBothProvidersAndRestoresTheMatchingCache() = runBlocking {
        for (mode in NiuTransMode.entries) {
            val first = settings(mode)
            val second = first.copy(niuTransApiKey = "second-account")
            val count = AtomicInteger()
            withTranslator({ "application/json" to """{"tgtText":"result-N"}""".replace("N", count.incrementAndGet().toString()) }) { translator ->
                assertEquals(mode.name, "result-1", translator.translate("same", first))
                assertEquals(mode.name, "result-2", translator.translate("same", second))
                assertEquals(mode.name, "result-2", translator.translate("same", second))
                assertEquals(mode.name, "result-1", translator.translate("same", first))
                val missing = runCatching { translator.translate("same", first.copy(niuTransApiKey = "   ")) }
                assertTrue(mode.name, missing.exceptionOrNull() is TranslationException)
                assertEquals(mode.name, 2, count.get())
            }
        }
    }

    @Test
    fun aTruncatedSseOrJsonReplyCanBeRetriedAndOnlySuccessfulTextIsCached() = runBlocking {
        val count = AtomicInteger()
        val pro = settings(NiuTransMode.PRO)
        withTranslator({
            when (count.incrementAndGet()) {
                1 -> "text/event-stream" to listOf(
                    """{"type":"delta","seq":1,"delta":"draft"}""",
                    """{"type":"done","result":"draft","finishReason":"length"}""",
                ).joinToString("\n\n", postfix = "\n\n") { "data: " + it }
                2 -> "application/json" to """{"type":"done","result":"draft","finishReason":"content_filter"}"""
                else -> "text/event-stream" to """data: {"type":"done","result":"complete","finishReason":"stop"}""" + "\n\n"
            }
        }) { translator ->
            repeat(2) {
                val failed = runCatching { translator.translateStream("source", pro).toList() }
                assertTrue(failed.exceptionOrNull() is TranslationException)
            }
            assertEquals(listOf("complete"), translator.translateStream("source", pro).toList())
            assertEquals("complete", translator.translate("source", pro))
            assertEquals(3, count.get())
        }
    }

    @Test
    fun diagnosticsRedactAnEscapedValueAndCredentialsInQueryParameters() {
        val raw = """{"authStr":"before\"after","access_token":"inner"} https://mock/?apiKey=first&token=second"""
        val result = NiuTransDiagnosticPolicy.sanitize(raw)
        for (privatePart in listOf("before", "after", "inner", "first", "second")) {
            assertFalse(result, result.contains(privatePart))
        }
        assertTrue(result, result.contains("apiKey=***&token=***"))
    }


    @Test
    fun batchCallbacksKeepTheCallingThreadAndImmediateRowsHaveZeroDuration() = runBlocking {
        val thread = Thread.currentThread()
        var calls = 0
        withTranslator({
            calls++
            "application/json" to if (calls == 1) """{"tgtText":"saved"}""" else
                """{"tgtList":[{"srcText":"one","tgtText":"first"},{"srcText":"two","tgtText":"second"}]}"""
        }) { translator ->
            val flash = settings(NiuTransMode.FLASH)
            translator.translate("cached", flash)
            val updates = mutableListOf<BatchTranslationUpdate>()
            val results = translator.translateBatchIncremental(listOf("one", "cached", "", "two", "x".repeat(5001)), flash) {
                assertEquals(thread, Thread.currentThread())
                updates += it
            }
            assertEquals(listOf("first", "saved", null, "second", null), results)
            assertEquals(listOf(1, 4, 0, 3), updates.map { it.index })
            assertEquals(listOf(0L, 0L), updates.take(2).map { it.elapsedMs })
            assertEquals(updates[2].elapsedMs, updates[3].elapsedMs)
        }
    }

    @Test
    fun aRequestReceiving503IsSentOnceUntilTheCallerRetries() = runBlocking {
        val server = java.net.ServerSocket(0, 3, java.net.InetAddress.getByName("127.0.0.1"))
        val calls = AtomicInteger()
        val listener = kotlin.concurrent.thread(isDaemon = true) {
            runCatching {
                while (!server.isClosed) server.accept().use { socket ->
                    socket.soTimeout = 4000
                    val input = socket.getInputStream().bufferedReader(Charsets.US_ASCII)
                    var length = 0
                    while (true) {
                        val line = input.readLine() ?: return@use
                        if (line.isEmpty()) break
                        if (line.startsWith("Content-Length:", true)) length = line.substringAfter(':').trim().toInt()
                    }
                    repeat(length) { input.read() }
                    val first = calls.incrementAndGet() == 1
                    val status = if (first) "503 Service Unavailable\r\nRetry-After: 0" else "200 OK"
                    val body = if (first) "{}" else """{"tgtText":"complete"}"""
                    val header = "HTTP/1.1 " + status + "\r\nContent-Type: application/json\r\nContent-Length: " +
                        body.length + "\r\nConnection: close\r\n\r\n"
                    socket.getOutputStream().apply { write((header + body).toByteArray(Charsets.US_ASCII)); flush() }
                }
            }
        }
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            chain.proceed(chain.request().newBuilder().url("http://127.0.0.1:" + server.localPort + "/translate").build())
        }.build()
        try {
            val translator = NiuTransTranslator(client, Json, TranslationCache())
            val config = settings(NiuTransMode.FLASH)
            val first = runCatching { translator.translate("once", config) }
            assertTrue(first.exceptionOrNull()?.message.orEmpty().contains("503"))
            assertEquals(1, calls.get())
            assertEquals("complete", translator.translate("once", config))
            assertEquals(2, calls.get())
        } finally {
            server.close()
            listener.join(1000)
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdownNow()
        }
    }


    private fun settings(mode: NiuTransMode) = Settings(
        niuTransMode = mode,
        niuTransApiKey = "first-account",
        niuTransAppId = "app",
        sourceLang = "en",
        targetLang = "ru",
        retryFailedTranslation = false,
    )

    private suspend fun withTranslator(next: () -> Pair<String, String>, check: suspend (NiuTransTranslator) -> Unit) {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val (mime, data) = next()
            Response.Builder()
                .request(chain.request())
                .protocol(Protocol.HTTP_1_1)
                .code(200)
                .message("OK")
                .body(data.toResponseBody(mime.toMediaType()))
                .build()
        }.build()
        try {
            check(NiuTransTranslator(client, Json, TranslationCache()))
        } finally {
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdownNow()
        }
    }
}
