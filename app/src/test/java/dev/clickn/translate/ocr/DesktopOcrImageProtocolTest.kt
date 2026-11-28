package dev.clickn.translate.ocr

import java.io.IOException
import java.util.Base64
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class DesktopOcrImageProtocolTest {
    @Test fun postsExactlyOneIntactImageAndTheRequestedOptions() {
        for (size in listOf(0, 1, 2, 3, 5, 511, 8192, 16001)) {
            val data = ByteArray(size) { ((it * 71 + 9) % 256).toByte() }
            val image = OcrImageBytes().apply { write(data) }
            val opts = buildJsonObject { put("ocr.language", "русский"); put("ocr.cls", false) }
            for (name in listOf("image", "base64")) {
                val params = opts.takeIf { name == "base64" }
                val body = image.jsonBody(name, params)
                val sink = Buffer()
                body.writeTo(sink)
                assertEquals(body.contentLength(), sink.size)
                val sent = Json.parseToJsonElement(sink.readUtf8()).jsonObject
                assertArrayEquals(data, Base64.getDecoder().decode(sent.getValue(name).jsonPrimitive.content))
                assertEquals(params, sent["options"])
                assertEquals(if (params == null) 1 else 2, sent.size)
            }
        }
    }

    @Test fun appendsTheRouteBeforeTheEncodedQueryAndKeepsAnExistingRoute() {
        val expected = "http://localhost:2880/proxy/api/ocr?token=a%2Bb"
        for (path in listOf("/proxy", "/proxy/", "/proxy/api/ocr", "/proxy/api/ocr/")) {
            assertEquals(expected, desktopOcrEndpoint("http://LocalHost:2880" + path + "?token=a%2Bb"))
        }
        assertNull(desktopOcrEndpoint("file:///tmp/server"))
        assertEquals("::1", desktopOcrCleartextHost("http://[::1]:9010"))
        assertNull(desktopOcrCleartextHost("https://example.org"))
    }

    @Test fun ignoresMalformedVerticesAndMeasuresBothPolygonFormats() {
        val bounds = { l: Int, t: Int, r: Int, b: Int -> listOf(l, t, r, b) }
        val pairs = Json.parseToJsonElement("""[null,["NaN",9],[1.4,-2.1],[5.6,14.2],["4"],[0,null]]""")
        val named = Json.parseToJsonElement("""[{"x":1.4,"y":-2.1},{},{"x":5.6,"y":14.2},{"x":"Infinity","y":100}]""")
        assertEquals(listOf(1,-2,6,14), desktopOcrBounds(pairs, false, bounds))
        assertEquals(listOf(1,-2,6,14), desktopOcrBounds(named, true, bounds))
        assertNull(desktopOcrBounds(JsonNull, true, bounds))
        assertNull(desktopOcrBounds(Json.parseToJsonElement("""[[0],[null,null],["Infinity",3]]"""), false, bounds))
    }

    @Test fun rejectsAnOversizedProviderReplyBeforeParsing() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(ByteArray(8 * 1024 * 1024 + 1).toResponseBody(null)).build()
        }.build()
        try {
            val failure = runCatching {
                client.newCall(Request.Builder().url("http://qa.invalid/").build()).readOcrReply("OCR") {
                    error("oversized payload was parsed")
                }
            }.exceptionOrNull()
            assertTrue(failure.toString(), failure is IOException)
        } finally {
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdownNow()
        }
    }
}
