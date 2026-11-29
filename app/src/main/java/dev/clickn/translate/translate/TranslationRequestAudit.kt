package dev.clickn.translate.translate

import dev.clickn.translate.BuildConfig
import okhttp3.Request
import okio.Buffer
import okio.utf8Size
import timber.log.Timber

internal object TranslationRequestAudit {
    private const val OUT = "TranslationRequest"
    private const val IN = "TranslationResponse"
    private val imageUri = Regex("""data:image/[\w.+-]+;base64,[A-Za-z0-9+/=_-]+""", RegexOption.IGNORE_CASE)
    private val imageField = Regex("""("data"\s*:\s*")[A-Za-z0-9+/=_-]{128,}"""")

    fun log(requestId: String, engine: String, kind: String, stream: Boolean, request: Request) {
        if (!BuildConfig.DEBUG) return
        val body = try {
            redactVisualPayload(requestPayload(request))
        } catch (_: Exception) {
            Timber.tag(OUT).w("outbound request=%s engine=%s kind=%s body=unavailable", requestId, engine, kind)
            return
        }
        val chunks = chunkUtf8(body)
        val endpoint = request.url.newBuilder().username("").password("").query(null).fragment(null).build()
        Timber.tag(OUT).i(
            "outbound request=%s engine=%s kind=%s stream=%s method=%s url=%s bodyChars=%d bodyUtf8Bytes=%d parts=%d",
            requestId, engine, kind, stream, request.method, endpoint, body.length, body.utf8Size(), chunks.size,
        )
        chunks.forEachIndexed { index, part ->
            Timber.tag(OUT).i("outbound request=%s bodyPart=%d/%d body=%s", requestId, index + 1, chunks.size, part)
        }
    }

    fun logStructuredResponse(requestId: String, engine: String, body: String) {
        if (!BuildConfig.DEBUG) return
        val safe = redactVisualPayload(body)
        val chunks = chunkUtf8(safe)
        Timber.tag(IN).i("inbound request=%s engine=%s kind=translation_batch bodyChars=%d bodyUtf8Bytes=%d parts=%d",
            requestId, engine, safe.length, safe.utf8Size(), chunks.size)
        chunks.forEachIndexed { index, part ->
            Timber.tag(IN).i("inbound request=%s bodyPart=%d/%d body=%s", requestId, index + 1, chunks.size, part)
        }
    }

    fun logMalformedStreamEvent(requestId: String, engine: String, eventIndex: Int, payload: String) {
        if (!BuildConfig.DEBUG) return
        val safe = redactVisualPayload(payload)
        val chunks = chunkUtf8(safe)
        Timber.tag(IN).w(
            "inbound request=%s engine=%s kind=translation_batch malformedEvent=%d bodyChars=%d bodyUtf8Bytes=%d parts=%d",
            requestId, engine, eventIndex, safe.length, safe.utf8Size(), chunks.size,
        )
        chunks.forEachIndexed { index, part ->
            Timber.tag(IN).w("inbound request=%s malformedEvent=%d bodyPart=%d/%d body=%s",
                requestId, eventIndex, index + 1, chunks.size, part)
        }
    }

    internal fun requestPayload(request: Request): String {
        val body = request.body ?: return ""
        if (body.isDuplex() || body.isOneShot()) return "[streaming body omitted]"
        return Buffer().use { sink ->
            body.writeTo(sink)
            sink.readUtf8()
        }
    }

    internal fun redactVisualPayload(payload: String): String {
        val masked = imageUri.replace(payload, "data:image/[redacted];base64,[image omitted]")
        return imageField.replace(masked) { match -> match.groupValues[1] + "[image omitted]\"" }
    }

    internal fun chunkUtf8(value: String, maxUtf8Bytes: Int = 3000): List<String> {
        require(maxUtf8Bytes >= 4) { "A chunk must fit an entire Unicode scalar" }
        if (value.length <= maxUtf8Bytes / 3 || value.utf8Size() <= maxUtf8Bytes) return listOf(value)
        return buildList {
            var start = 0
            var i = 0
            var remaining = maxUtf8Bytes
            while (i < value.length) {
                val cp = value.codePointAt(i)
                val cost = when (cp) {
                    in 0..0x7f, in 0xd800..0xdfff -> 1
                    in 0x80..0x7ff -> 2
                    in 0x800..0xffff -> 3
                    else -> 4
                }
                if (cost > remaining) {
                    add(value.substring(start, i))
                    start = i
                    remaining = maxUtf8Bytes
                }
                remaining -= cost
                i += Character.charCount(cp)
            }
            add(value.substring(start))
        }
    }
}
