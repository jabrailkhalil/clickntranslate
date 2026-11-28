package dev.clickn.translate.network

import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlinx.serialization.json.Json
import okhttp3.Headers
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.MediaType
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSink
import okio.BufferedSource
import okio.ForwardingSink
import okio.ForwardingSource
import okio.buffer
import timber.log.Timber

internal enum class HttpBodyLogPolicy { METADATA_ONLY }

private inline fun observeHttp(block: () -> Unit) {
    try {
        block()
    } catch (_: Exception) {
        // Observers must not change the result of network I/O.
    } catch (_: OutOfMemoryError) {
        // A debug log may be dropped when a model download puts pressure on memory.
    }
}

internal class DebugHttpWireLoggingInterceptor(private val logger: (String) -> Unit = ::wireMessage) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val req = chain.request()
        val id = "#${sequence.incrementAndGet()}"
        val start = System.nanoTime()
        fun ms() = (System.nanoTime() - start).coerceAtLeast(0L) / 1_000_000
        fun line(text: String) = observeHttp { logger("$id $text") }
        fun headers(direction: String, values: Headers) {
            if (values.size == 0) line("$direction-headers=<empty>")
            for ((k, v) in values) line("$direction-header $k: ${DebugHttpLogSanitizer.header(k, v)}")
        }
        val inspectText = req.tag(HttpBodyLogPolicy::class.java) != HttpBodyLogPolicy.METADATA_ONLY
        var outgoing = req
        observeHttp {
            line("--> ${req.method} ${DebugHttpLogSanitizer.url(req.url)}")
            headers("request", req.headers)
            val payload = req.body
            if (payload == null) {
                line("request-body=<empty>")
            } else {
                val length = payload.contentLength()
                val type = payload.contentType()
                when {
                    !inspectText || !DebugHttpLogSanitizer.isTextBody(type) -> line("request-body=<binary length=$length>")
                    payload.isOneShot() || payload.isDuplex() || length !in 0..BoundedHttpBodyCapture.MAX_BYTES ->
                        line("request-body=<omitted length=$length>")
                    else -> outgoing = req.newBuilder().method(req.method, observedRequest(payload, length, type) { line("request-body=$it") }).build()
                }
            }
        }
        val reply = try {
            chain.proceed(outgoing)
        } catch (error: Throwable) {
            line("<-- FAILED elapsedMs=${ms()} ${error.javaClass.simpleName}")
            throw error
        }
        line("<-- HTTP ${reply.code} ${reply.message} headersMs=${ms()}")
        observeHttp { headers("response", reply.headers) }
        val body = reply.body ?: return reply.also { line("response-body=<empty> totalMs=${ms()}") }
        return reply.newBuilder().body(object : ResponseBody() {
            private val complete = AtomicBoolean()
            private val text = inspectText && DebugHttpLogSanitizer.isTextBody(body.contentType())
            private val capture = BoundedHttpBodyCapture(text)
            private val input by lazy {
                object : ForwardingSource(body.source()) {
                    override fun read(sink: Buffer, byteCount: Long): Long {
                        val offset = sink.size
                        try {
                            val count = super.read(sink, byteCount)
                            if (count < 0) finish("complete") else observeHttp { capture.copyFrom(sink, offset, count) }
                            return count
                        } catch (error: Throwable) {
                            finish("read_failed:${error.javaClass.simpleName}")
                            throw error
                        }
                    }
                    override fun close() {
                        try { super.close() } finally { finish("closed") }
                    }
                }.buffer()
            }

            override fun contentType() = body.contentType()
            override fun contentLength() = body.contentLength()
            override fun source(): BufferedSource = input

            private fun finish(reason: String) {
                if (!complete.compareAndSet(false, true)) return
                try {
                    observeHttp {
                        val shown = if (text) capture.finish(body.contentType(), reason == "complete") else "<binary length=${body.contentLength()}>"
                        line("response-body=$shown outcome=$reason totalMs=${ms()}")
                    }
                } finally { capture.clear() }
            }
        }).build()
    }

    // Observe the bytes OkHttp actually writes. A repeatable request is still serialized only once per attempt.
    private fun observedRequest(body: RequestBody, size: Long, type: MediaType?, report: (String) -> Unit) =
        object : RequestBody() {
            override fun contentLength() = size
            override fun contentType() = type
            override fun writeTo(sink: BufferedSink) {
                val capture = BoundedHttpBodyCapture()
                try {
                    val output = object : ForwardingSink(sink) {
                        override fun write(source: Buffer, byteCount: Long) {
                            observeHttp { capture.copyFrom(source, 0, byteCount) }
                            super.write(source, byteCount)
                        }
                    }.buffer()
                    body.writeTo(output)
                    output.emit()
                    observeHttp { report(capture.finish(type, true)) }
                } finally { capture.clear() }
            }
        }

    private companion object { val sequence = AtomicLong() }
}

internal object DebugHttpLogSanitizer {
    private const val HIDDEN = "***"
    private val exact = setOf("authorization", "proxyauthorization", "cookie", "setcookie", "secretkey", "authstr", "signature")
    private val formField = Regex("""(^|[?&])([a-zA-Z0-9_-]+)=([^&\s]*)""")

    private fun secret(name: String): Boolean {
        val key = name.lowercase().filter { it.isLetterOrDigit() }
        return key in exact || key.endsWith("apikey") || key.endsWith("token") || key.endsWith("secret") || key.endsWith("password")
    }

    fun header(name: String, value: String) = if (secret(name)) HIDDEN else value

    fun url(url: HttpUrl): String {
        val safe = url.newBuilder()
        if (url.username.isNotEmpty()) safe.username(HIDDEN)
        if (url.password.isNotEmpty()) safe.password(HIDDEN)
        for (parameter in url.queryParameterNames) if (secret(parameter)) safe.setQueryParameter(parameter, HIDDEN)
        return safe.build().toString()
    }

    fun isTextBody(contentType: MediaType?): Boolean {
        if (contentType == null) return false
        return contentType.type.equals("text", true) || textSubtypes.any { contentType.subtype.contains(it, true) }
    }
    private val textSubtypes = listOf("json", "xml", "javascript", "form", "event-stream")

    // Find complete JSON keys and skip escaped quotes without recursive pattern matching.
    fun payload(raw: String): String {
        val stripped = if ('"' !in raw) raw else buildString(raw.length) {
            var copied = 0
            var cursor = 0
            while (cursor < raw.length) {
                val start = raw.indexOf('"', cursor)
                if (start < 0) break
                val closing = quoteEnd(raw, start)
                if (closing == raw.length) break
                cursor = closing + 1
                var field = cursor
                while (field < raw.length && raw[field].isWhitespace()) field++
                if (field == raw.length || raw[field] != ':') continue
                val label = raw.substring(start + 1, closing)
                val key = if ('\\' in label) {
                    runCatching { Json.decodeFromString<String>(raw.substring(start, cursor)) }.getOrNull() ?: continue
                } else label
                if (!secret(key)) continue
                field++
                while (field < raw.length && raw[field].isWhitespace()) field++
                append(raw, copied, field)
                if (field < raw.length && raw[field] == '"') {
                    append('"').append(HIDDEN)
                    val end = quoteEnd(raw, field)
                    if (end < raw.length) append('"')
                    cursor = (end + 1).coerceAtMost(raw.length)
                } else {
                    append('"').append(HIDDEN).append('"')
                    cursor = endOfValue(raw, field)
                }
                copied = cursor
            }
            append(raw, copied, raw.length)
        }
        if ('=' !in stripped) return stripped
        return formField.replace(stripped) { field ->
            if (secret(field.groupValues[2])) field.groupValues[1] + field.groupValues[2] + "=" + HIDDEN else field.value
        }
    }

    private fun quoteEnd(raw: String, quote: Int): Int {
        var i = quote + 1
        while (i < raw.length) when (raw[i]) {
            '\\' -> i += 2
            '"' -> return i
            else -> i++
        }
        return raw.length
    }

    private fun endOfValue(raw: String, start: Int): Int {
        var depth = 0
        var i = start
        while (i < raw.length) {
            when (raw[i]) {
                '"' -> i = quoteEnd(raw, i)
                '[', '{' -> depth++
                ']', '}' -> if (depth == 0) return i else depth--
                ',' -> if (depth == 0) return i
            }
            i++
        }
        return minOf(raw.length, i)
    }
}

internal class BoundedHttpBodyCapture(private val enabled: Boolean = true) {
    private val held = Buffer()
    private var overflow = false
    internal val retainedBytes get() = held.size

    fun copyFrom(source: Buffer, offset: Long, count: Long) {
        if (!enabled || overflow) return
        if (count > MAX_BYTES - held.size) {
            overflow = true
            held.clear()
        } else try {
            source.copyTo(held, offset, count)
        } catch (e: Throwable) {
            overflow = true
            held.clear()
            throw e
        }
    }

    fun finish(type: MediaType?, complete: Boolean): String {
        if (!enabled) return "<binary>"
        if (!complete) return "<incomplete body omitted>"
        if (overflow) return "<body omitted: exceeds $MAX_BYTES bytes>"
        return DebugHttpLogSanitizer.payload(held.readString(type?.charset(Charsets.UTF_8) ?: Charsets.UTF_8))
    }
    fun clear() = held.clear()
    companion object { const val MAX_BYTES = 65_536L }
}

private fun wireMessage(message: String) {
    if (message.isEmpty()) return
    for (start in message.indices step 3000) {
        val slice = message.substring(start, minOf(start + 3000, message.length))
        if (message.length <= 3000) Timber.tag("HttpWire").d(" %s", slice)
        else Timber.tag("HttpWire").d(" part=%d %s", start / 3000 + 1, slice)
    }
}
