package dev.clickn.translate.tts

import android.content.ContextWrapper
import java.io.IOException
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MiniMaxVoiceManagerTransportTest {
    @Test
    fun designNeverAutomaticallyReplaysThePaidPostAfterAServiceUnavailableResponse() = runBlocking {
        val endpoint = ServerSocket(0, 2, InetAddress.getByName("127.0.0.1"))
        val requests = AtomicInteger()
        val server = thread(isDaemon = true, name = "minimax-voice-test-server") {
            try {
                while (!endpoint.isClosed) endpoint.accept().use { socket ->
                    val input = socket.getInputStream().bufferedReader()
                    var length = 0
                    while (true) {
                        val line = input.readLine() ?: return@use
                        if (line.isEmpty()) break
                        if (line.startsWith("Content-Length:", true)) length = line.substringAfter(':').trim().toInt()
                    }
                    repeat(length) { input.read() }
                    val first = requests.incrementAndGet() == 1
                    val body = if (first) "{}" else """{"voice_id":"a-created-voice"}"""
                    val code = if (first) "503 Service Unavailable\r\nRetry-After: 0" else "200 OK"
                    val response = "HTTP/1.1 " + code + "\r\nContent-Length: " + body.length + "\r\nConnection: close\r\n\r\n" + body
                    socket.getOutputStream().write(response.toByteArray())
                }
            } catch (_: java.net.SocketException) {
                // The test closes the listener after the operation finishes.
            }
        }
        val http = OkHttpClient()
        try {
            val manager = MiniMaxVoiceManager(ContextWrapper(null), http, Json)
            val origin = "http://127.0.0.1:" + endpoint.localPort
            val result = runCatching { manager.designVoice(MiniMaxVoiceDesignRequest(origin, "local", "a description", "a preview")) }
            assertTrue(result.exceptionOrNull() is IOException)
            assertEquals(1, requests.get())
        } finally {
            endpoint.close()
            server.join(1000)
            http.connectionPool.evictAll()
            http.dispatcher.executorService.shutdownNow()
        }
    }
}
