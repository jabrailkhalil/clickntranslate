package dev.clickn.translate.tts

import java.io.IOException
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class TtsHttpWireTest {
    @Test fun binaryAndEncodedAudioUseOnePaidPostAndReleaseTheBody() = runBlocking {
        for ((format, body) in listOf(SpeechWireFormat.AUDIO to "ABC", SpeechWireFormat.GENERIC to """{"audioBase64":"QUJD"}""")) {
            val count = AtomicInteger()
            val client = OkHttpClient.Builder().addInterceptor {
                count.incrementAndGet()
                assertEquals("Bearer fixture", it.request().header("Authorization"))
                assertEquals("POST", it.request().method)
                assertTrue(it.request().body!!.isOneShot())
                val type = if (format == SpeechWireFormat.AUDIO) "audio/mpeg" else "application/json"
                Response.Builder().request(it.request()).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                    .header("Content-Type", type).body(body.toResponseBody(type.toMediaType())).build()
            }.build()
            val request = SpeechHttpRequest("http://localhost/test", "{}", format, "fixture").request()
            val audio = client.newCall(request).awaitSpeechAudio(format, Json)
            assertArrayEquals("ABC".encodeToByteArray(), audio.bytes)
            assertEquals(1, count.get())
            client.dispatcher.executorService.shutdown()
        }
    }
    @Test fun htmlNeverReachesPlayback() = runBlocking {
        val type = "text/html"
        val client = OkHttpClient.Builder().addInterceptor {
            Response.Builder().request(it.request()).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .header("Content-Type", type).body("error".toResponseBody(type.toMediaType())).build()
        }.build()
        val request = SpeechHttpRequest("http://localhost/test", "{}", SpeechWireFormat.AUDIO).request()
        val failure = runCatching { client.newCall(request).awaitSpeechAudio(SpeechWireFormat.AUDIO, Json) }.exceptionOrNull()
        assertTrue(failure is IllegalArgumentException)
        client.dispatcher.executorService.shutdown()
    }

    @Test fun oversizedAdvertisedAudioIsRejectedBeforeReading() = runBlocking {
        val bytes = Buffer().writeUtf8("unread sentinel")
        val body = object : ResponseBody() {
            override fun contentLength() = 21L * 1024 * 1024
            override fun contentType() = "audio/mpeg".toMediaType()
            override fun source() = bytes
        }
        val client = OkHttpClient.Builder().addInterceptor {
            Response.Builder().request(it.request()).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .header("Content-Type", "audio/mpeg").body(body).build()
        }.build()
        try {
            val request = SpeechHttpRequest("http://localhost/test", "{}", SpeechWireFormat.AUDIO).request()
            val failure = runCatching { client.newCall(request).awaitSpeechAudio(SpeechWireFormat.AUDIO, Json) }.exceptionOrNull()
            assertTrue(failure is IOException)
            assertEquals("unread sentinel", bytes.readUtf8())
        } finally { client.dispatcher.executorService.shutdown() }
    }
}
