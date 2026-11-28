package dev.clickn.translate.translate

import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import okhttp3.OkHttpClient
import okhttp3.Request
import org.junit.Assert.assertTrue
import org.junit.Test

class CancellableTranslationResponseTest {
    @Test fun cancellationClosesTheConnectionWhileWaitingForHeaders() = verifyCancellation(afterHeaders = false)
    @Test fun cancellationClosesTheConnectionWhileWaitingForTheNextToken() = verifyCancellation(afterHeaders = true)

    private fun verifyCancellation(afterHeaders: Boolean) = runBlocking {
        val listener = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))
        val accepted = AtomicReference<Socket>()
        val requestRead = CompletableDeferred<Unit>()
        val firstByteRead = CompletableDeferred<Unit>()
        val disconnected = CompletableDeferred<Boolean>()
        val server = thread(isDaemon = true, name = "translation-test-server") {
            try {
                listener.accept().use { socket ->
                    accepted.set(socket)
                    val input = socket.getInputStream().bufferedReader()
                    while (!input.readLine().isNullOrEmpty()) { /* Read the GET headers. */ }
                    requestRead.complete(Unit)
                    if (afterHeaders) {
                        socket.getOutputStream().apply {
                            write("HTTP/1.1 200 OK\r\nContent-Length: 64\r\nConnection: close\r\n\r\nA".toByteArray())
                            flush()
                        }
                    }
                    disconnected.complete(input.read() == -1)
                }
            } catch (failure: Exception) {
                disconnected.completeExceptionally(failure)
            }
        }
        val http = OkHttpClient()
        try {
            val req = Request.Builder().url("http://127.0.0.1:" + listener.localPort + "/translation").build()
            val call = http.newCall(req)
            val result = async(Dispatchers.IO) {
                call.executeForTranslation().use { response ->
                    val body = requireNotNull(response.body).source()
                    body.readByte()
                    firstByteRead.complete(Unit)
                    body.readByte()
                }
            }
            try {
                withTimeout(5_000) {
                    requestRead.await()
                    if (afterHeaders) firstByteRead.await()
                    result.cancelAndJoin()
                    assertTrue(disconnected.await())
                }
                assertTrue(call.isCanceled())
            } finally {
                accepted.get()?.close()
                result.cancelAndJoin()
            }
        } finally {
            listener.close()
            server.join(1_000)
            http.connectionPool.evictAll()
            http.dispatcher.executorService.shutdownNow()
        }
    }
}
