package dev.clickn.translate.network

import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import dev.clickn.translate.util.ScreenWakePerformanceContext
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import okhttp3.Call
import okhttp3.EventListener
import okhttp3.Handshake
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import timber.log.Timber

internal data class NetworkPhaseTiming(
    val host: String, val outcome: String, val headersMs: Long, val dnsMs: Long, val connectMs: Long,
    val tlsMs: Long, val serverWaitMs: Long, val reusedConnection: Boolean, val connectAttempts: Int,
    val firstRequestAfterWake: Boolean = false, val wakeAgeMs: Long? = null,
    val screenOffDurationMs: Long? = null, val idleConnectionsCleared: Int? = null,
) {
    fun logMessage(): String {
        val core = "[network] host=$host outcome=$outcome headersMs=$headersMs dnsMs=$dnsMs connectMs=$connectMs " +
            "tlsMs=$tlsMs serverWaitMs=$serverWaitMs reused=$reusedConnection attempts=$connectAttempts"
        if (!firstRequestAfterWake) return core
        return buildString {
            append(core).append(" firstAfterWake=true")
            wakeAgeMs?.let { append(" wakeAgeMs=").append(it) }
            screenOffDurationMs?.let { append(" screenOffMs=").append(it) }
            idleConnectionsCleared?.let { append(" evictedIdle=").append(it) }
        }
    }
}

internal class NetworkPerformanceEventListener(
    private val host: String,
    @Suppress("UNUSED_PARAMETER") performanceDiagnostics: RuntimePerformanceDiagnostics,
    private val wakeContext: ScreenWakePerformanceContext? = null,
    private val nowNanos: () -> Long = System::nanoTime,
) : EventListener() {
    private class Stopwatch {
        private var running = false
        private var start = 0L
        private var total = 0L
        val milliseconds get() = total / 1_000_000L

        fun begin(at: Long) { start = at; running = true }
        fun end(at: Long) {
            if (running) total += (at - start).coerceAtLeast(0L)
            running = false
        }
    }

    private val launched = nowNanos()
    private val dns = Stopwatch()
    private val tcp = Stopwatch()
    private val tls = Stopwatch()
    private var requestSent: Long? = null
    private var attempts = 0
    private var logged = false

    override fun dnsStart(call: Call, domainName: String) = dns.begin(nowNanos())
    override fun dnsEnd(call: Call, domainName: String, inetAddressList: List<InetAddress>) = dns.end(nowNanos())
    override fun connectStart(call: Call, inetSocketAddress: InetSocketAddress, proxy: Proxy) {
        attempts++
        tcp.begin(nowNanos())
    }
    override fun secureConnectStart(call: Call) = tls.begin(nowNanos())
    override fun secureConnectEnd(call: Call, handshake: Handshake?) = tls.end(nowNanos())

    private fun socketFinished() {
        val at = nowNanos()
        tcp.end(at)
        tls.end(at)
    }

    override fun connectEnd(call: Call, inetSocketAddress: InetSocketAddress, proxy: Proxy, protocol: Protocol?) = socketFinished()
    override fun connectFailed(call: Call, inetSocketAddress: InetSocketAddress, proxy: Proxy, protocol: Protocol?, ioe: IOException) = socketFinished()
    override fun requestHeadersEnd(call: Call, request: Request) { requestSent = nowNanos() }
    override fun requestBodyEnd(call: Call, byteCount: Long) { requestSent = nowNanos() }
    override fun responseHeadersEnd(call: Call, response: Response) = finish("http_${response.code}")
    override fun callFailed(call: Call, ioe: IOException) = finish("failed_${ioe.javaClass.simpleName}")

    @Synchronized private fun finish(outcome: String) {
        if (logged) return
        logged = true
        val end = nowNanos()
        fun duration(start: Long) = (end - start).coerceAtLeast(0L) / 1_000_000L
        val timing = NetworkPhaseTiming(host, outcome, duration(launched), dns.milliseconds, tcp.milliseconds,
            tls.milliseconds, requestSent?.let(::duration) ?: 0L, attempts == 0, attempts, wakeContext != null,
            wakeContext?.wakeAgeMs, wakeContext?.screenOffDurationMs, wakeContext?.idleConnectionsCleared)
        Timber.tag(NETWORK_PERF_TAG).i(timing.logMessage())
    }

    class Factory(private val performanceDiagnostics: RuntimePerformanceDiagnostics) : EventListener.Factory {
        override fun create(call: Call): EventListener {
            val wake = performanceDiagnostics.claimFirstNetworkRequestAfterWake()
            return NetworkPerformanceEventListener(call.request().url.host, performanceDiagnostics, wake)
        }
    }
}
