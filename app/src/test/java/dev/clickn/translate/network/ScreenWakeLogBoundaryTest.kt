// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.network

import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.di.AppModule
import dev.clickn.translate.di.PrivateCleartextInterceptor
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import okhttp3.EventListener
import okhttp3.Request
import org.junit.Assert.*
import org.junit.Test

class ScreenWakeLogBoundaryTest {
    @Test fun normalWakeRecoveryOnlyGoesToLogcat() {
        val source = File("src/main/java/dev/clickn/translate/network/ScreenWakeNetworkRecovery.kt").readText()
        assertFalse(source.contains("LogRepository"))
        listOf(
            "connections.evictIdle()",
            "pool.evictAll()",
            "performanceDiagnostics.onScreenWake(",
            "Timber.tag(NETWORK_PERF_TAG).i(message)",
            "[network-wake] cleared idle cloud connections=",
        ).forEach { assertTrue(it, source.contains(it)) }
    }

    @Test fun wakeDoesNotNeedAClientAndOnlyEvictsIdleConnectionsAfterTheFirstRequest() {
        val connections = ScreenWakeConnections()
        assertEquals(0, connections.evictIdle())
        val shared = AppModule.provideOkHttp(
            PrivateCleartextInterceptor(), RuntimePerformanceDiagnostics(LogRepository()), connections,
        )
        // The performance listener reads Android's clock. This JVM call shares the actual app pool.
        val client = shared.newBuilder().eventListener(EventListener.NONE).build()
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { server ->
            val peer = FutureTask {
                server.accept().use { socket ->
                    socket.soTimeout = 10_000
                    val reader = socket.getInputStream().bufferedReader()
                    while (!reader.readLine().isNullOrEmpty()) Unit
                    socket.getOutputStream().write("HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK".toByteArray())
                    reader.read()
                }
            }
            Thread(peer, "wake-connection-fixture").apply { isDaemon = true }.start()
            try {
                val request = Request.Builder().url("http://127.0.0.1:" + server.localPort + "/").build()
                client.newCall(request).execute().use { response ->
                    assertEquals(0, connections.evictIdle())
                    assertEquals("OK", response.body!!.string())
                }
                assertEquals(1, shared.connectionPool.idleConnectionCount())
                assertEquals(1, connections.evictIdle())
                assertEquals(-1, peer.get(10, TimeUnit.SECONDS))
                assertEquals(0, shared.connectionPool.connectionCount())
                assertEquals(0, connections.evictIdle())
            } finally {
                shared.connectionPool.evictAll()
                peer.cancel(true)
            }
        }
    }
}
