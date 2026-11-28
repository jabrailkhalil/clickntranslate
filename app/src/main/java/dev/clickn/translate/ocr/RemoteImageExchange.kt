package dev.clickn.translate.ocr

import android.graphics.Bitmap
import dev.clickn.translate.network.HttpBodyLogPolicy
import okhttp3.Request
import dev.clickn.translate.translate.executeForTranslation
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.OutputStream
import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Call
import okhttp3.RequestBody
import okio.BufferedSink
import kotlin.math.roundToInt

/** Screen pixels, credentials and recognized text stay out of debug body logs. */
internal fun screenOcrRequest() = Request.Builder().tag(HttpBodyLogPolicy::class.java, HttpBodyLogPolicy.METADATA_ONLY)

internal fun desktopOcrEndpoint(raw: String): String? {
    val url = raw.trim().toHttpUrlOrNull() ?: return null
    val path = url.encodedPath.trimEnd('/')
    val route = if (path.endsWith("/api/ocr")) path else "$path/api/ocr"
    return url.newBuilder().encodedPath(route).build().toString()
}

internal fun desktopOcrCleartextHost(raw: String) = raw.trim().toHttpUrlOrNull()?.takeIf { !it.isHttps }?.host

internal fun JsonElement?.ocrField() = (this as? JsonPrimitive)?.contentOrNull

internal fun Json.ocrObject(raw: String, service: String): JsonObject =
    try { parseToJsonElement(raw) as? JsonObject ?: throw IllegalArgumentException("Expected an object") }
    catch (e: IllegalArgumentException) { throw IllegalStateException("$service returned invalid JSON", e) }

/** Both desktop engines describe polygons. Umi sends [x,y] pairs and Luna sends named coordinates. */
internal inline fun <T> desktopOcrBounds(box: JsonElement?, named: Boolean,
                                         make: (Int, Int, Int, Int) -> T): T? {
    val points = box as? JsonArray ?: return null
    var minX = Int.MAX_VALUE
    var minY = Int.MAX_VALUE
    var maxX = Int.MIN_VALUE
    var maxY = Int.MIN_VALUE
    for (point in points) {
        val x: JsonElement?
        val y: JsonElement?
        if (named) {
            val pair = point as? JsonObject ?: continue
            x = pair["x"]; y = pair["y"]
        } else {
            val pair = point as? JsonArray ?: continue
            x = pair.getOrNull(0); y = pair.getOrNull(1)
        }
        val dx = (x as? JsonPrimitive)?.doubleOrNull ?: continue
        val dy = (y as? JsonPrimitive)?.doubleOrNull ?: continue
        if (!dx.isFinite() || !dy.isFinite()) continue
        val px = dx.roundToInt()
        val py = dy.roundToInt()
        minX = minOf(px, minX); maxX = maxOf(px, maxX)
        minY = minOf(py, minY); maxY = maxOf(py, maxY)
    }
    return if (minX > maxX) null else make(minX, minY, maxX, maxY)
}

/** Encode once, keep only the compressed image, and stream base64 directly into OkHttp's request body. */
internal class OcrImageBytes : ByteArrayOutputStream() {
    fun jsonBody(imageKey: String, options: JsonObject? = null): RequestBody {
        require(imageKey == "image" || imageKey == "base64")
        val prefix = "{\"$imageKey\":\"".encodeToByteArray()
        val suffix = (if (options == null) "\"}" else "\",\"options\":" + options + "}").encodeToByteArray()
        return object : RequestBody() {
            override fun isOneShot() = true
            override fun contentType() = "application/json; charset=utf-8".toMediaType()
            override fun contentLength() = prefix.size + ((size().toLong() + 2) / 3) * 4 + suffix.size
            override fun writeTo(sink: BufferedSink) {
                sink.write(prefix)
                val output = object : OutputStream() {
                    override fun write(value: Int) { sink.writeByte(value) }
                    override fun write(data: ByteArray, start: Int, length: Int) { sink.write(data, start, length) }
                }
                Base64.getEncoder().wrap(output).use { encoded -> this@OcrImageBytes.writeTo(encoded) }
                sink.write(suffix)
            }
        }
    }
}

internal fun Bitmap.encodedOcrPng(): OcrImageBytes {
    check(!isRecycled) { "OCR input is no longer available" }
    val readable = if (config == Bitmap.Config.HARDWARE) copy(Bitmap.Config.ARGB_8888, false) else this
    try {
        return OcrImageBytes().also { check(readable.compress(Bitmap.CompressFormat.PNG, 100, it)) { "Failed to encode OCR image" } }
    } finally { if (readable !== this) readable.recycle() }
}

internal suspend fun <T> Call.readOcrReply(service: String, parse: (String) -> T): T = withContext(Dispatchers.IO) {
    executeForTranslation().use { reply ->
        if (!reply.isSuccessful) throw IOException("$service HTTP " + reply.code)
        val body = reply.body ?: throw IOException("Empty $service response")
        val limit = 8L * 1024 * 1024
        if (body.contentLength() > limit || body.source().request(limit + 1)) throw IOException("$service response is too large")
        parse(body.source().readUtf8())
    }
}
