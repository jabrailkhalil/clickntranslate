package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.TencentOcrEndpoint
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.util.TencentSigner
import java.io.ByteArrayOutputStream
import java.util.Base64
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.abs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.RequestBody.Companion.toRequestBody

internal data class TencentLineBox(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun encloses(other: TencentLineBox) = left <= other.left && right >= other.right && top <= other.top && bottom >= other.bottom
    val area get() = (right - left).toLong() * (bottom - top)
}

internal data class TencentOcrLine(val text: String, val box: TencentLineBox, val score: Float, val language: String, val paragraph: Int?)

private fun JsonObject.intValue(key: String) = (get(key) as? JsonPrimitive)?.intOrNull

private fun tencentGeometry(row: JsonObject, width: Int, height: Int, useCorrectedBox: Boolean): TencentLineBox? {
    fun clipped(l: Long, t: Long, r: Long, b: Long): TencentLineBox? {
        val x = l.coerceIn(0L, width.toLong()).toInt()
        val y = t.coerceIn(0L, height.toLong()).toInt()
        val endX = r.coerceIn(0L, width.toLong()).toInt()
        val endY = b.coerceIn(0L, height.toLong()).toInt()
        return if (x < endX && y < endY) TencentLineBox(x, y, endX, endY) else null
    }
    var left = Int.MAX_VALUE
    var top = Int.MAX_VALUE
    var right = Int.MIN_VALUE
    var bottom = Int.MIN_VALUE
    for (element in (row["Polygon"] as? JsonArray).orEmpty()) {
        val point = element as? JsonObject ?: continue
        val x = point.intValue("X") ?: continue
        val y = point.intValue("Y") ?: continue
        left = minOf(x, left); right = maxOf(x, right)
        top = minOf(y, top); bottom = maxOf(y, bottom)
    }
    clipped(left.toLong(), top.toLong(), right.toLong(), bottom.toLong())?.let { return it }
    if (!useCorrectedBox) return null
    val fallback = row["ItemPolygon"] as? JsonObject ?: return null
    val x = fallback.intValue("X")?.toLong() ?: return null
    val y = fallback.intValue("Y")?.toLong() ?: return null
    val w = fallback.intValue("Width") ?: return null
    val h = fallback.intValue("Height") ?: return null
    return clipped(x, y, x + w, y + h)
}

private fun tencentParagraph(row: JsonObject, json: Json): Int? {
    val info = when (val value = row["AdvancedInfo"]) {
        is JsonObject -> value
        is JsonPrimitive -> try { json.parseToJsonElement(value.content) as? JsonObject } catch (_: IllegalArgumentException) { null }
        else -> null
    } ?: return null
    return ((info["Parag"] as? JsonObject)?.intValue("ParagNo") ?: info.intValue("ParagNo"))?.takeIf { it >= 0 }
}

private fun mergeTencentLines(group: List<TencentOcrLine>): TencentOcrLine {
    if (group.size == 1) return group.first()
    val visible = ArrayList<TencentOcrLine>(group.size)
    for (line in group.sortedByDescending { it.box.area }) {
        if (visible.none { it.box.encloses(line.box) }) visible += line
    }
    val bounds = TencentLineBox(visible.minOf { it.box.left }, visible.minOf { it.box.top },
        visible.maxOf { it.box.right }, visible.maxOf { it.box.bottom })
    val vertical = bounds.bottom - bounds.top > bounds.right - bounds.left
    val readingOrder = if (vertical) compareByDescending<TencentOcrLine> { it.box.left }.thenBy { it.box.top }
        else compareBy<TencentOcrLine> { it.box.top }.thenBy { it.box.left }
    val words = visible.sortedWith(readingOrder).joinToString(if (vertical) "" else " ") { it.text }
    return visible.first().copy(text = words, box = bounds, score = visible.sumOf { it.score.toDouble() }.div(visible.size).toFloat())
}

internal fun tencentScreenLines(raw: String, json: Json, agent: Boolean, width: Int, height: Int): List<TencentOcrLine> {
    val root = json.ocrObject(raw, "Tencent OCR")["Response"] as? JsonObject ?: error("Tencent OCR response missing")
    (root["Error"] as? JsonObject)?.let {
        error("Tencent OCR " + it["Code"].ocrField().orEmpty() + ": " + it["Message"].ocrField().orEmpty().take(200))
    }
    val pages = if (agent && root["Response"] is JsonArray) root["Response"] as JsonArray else listOf(root)
    return buildList {
        for (page in pages.filterIsInstance<JsonObject>()) {
            val rows = (page["TextDetections"] as? JsonArray).orEmpty()
            val angle = (page["Angle"] as? JsonPrimitive)?.doubleOrNull ?: 0.0
            val rotation = abs(angle % 360.0)
            val pageLanguage = page["Language"].ocrField() ?: root["Language"].ocrField() ?: "auto"
            val lines = rows.mapIndexedNotNull { i, element ->
                val row = element as? JsonObject ?: return@mapIndexedNotNull null
                val text = row["DetectedText"].ocrField()?.takeIf(String::isNotBlank) ?: return@mapIndexedNotNull null
                val box = tencentGeometry(row, width, height, rotation < 0.1 || rotation > 359.9)
                    ?: ocrFallbackBand(i, rows.size, height).let { TencentLineBox(0, it.first, width, it.last + 1) }
                val score = ((row["Confidence"] as? JsonPrimitive)?.doubleOrNull?.takeIf { it.isFinite() } ?: 100.0)
                    .coerceIn(0.0,100.0).toFloat() / 100f
                TencentOcrLine(text, box, score, row["Language"].ocrField() ?: pageLanguage, if (agent) tencentParagraph(row, json) else null)
            }
            if (agent && lines.size > 1 && lines.all { it.paragraph != null }) {
                addAll(lines.groupBy { it.paragraph }.values.map(::mergeTencentLines).sortedBy { it.box.top })
            } else addAll(lines)
        }
    }
}

@Singleton
class TencentOcrEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val settingsRepository: SettingsRepository,
    private val logRepository: LogRepository,
) : OcrEngine {
    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) = recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        check(settings.tencentSecretId.isNotBlank() && settings.tencentSecretKey.isNotBlank()) { appContext.getString(R.string.err_tencent_no_keys) }
        val endpoint = settings.tencentOcrEndpoint
        val request = withContext(Dispatchers.Default) {
            val jpg = ByteArrayOutputStream()
            val readable = if (bitmap.config == Bitmap.Config.HARDWARE) bitmap.copy(Bitmap.Config.ARGB_8888, false) else bitmap
            try { check(readable.compress(Bitmap.CompressFormat.JPEG, 85, jpg)) { "Could not encode OCR input" } }
            finally { if (readable !== bitmap) readable.recycle() }
            val payload = buildJsonObject {
                put("ImageBase64", Base64.getEncoder().encodeToString(jpg.toByteArray()))
                if (settings.tencentOcrLanguage.supportedOn(endpoint)) put("LanguageType", settings.tencentOcrLanguage.code)
            }.toString()
            val host = "ocr.tencentcloudapi.com"
            val headers = TencentSigner.signTc3(settings.tencentSecretId, settings.tencentSecretKey, "ocr", host,
                settings.tencentRegion.ifBlank { "ap-guangzhou" }, endpoint.action, "2018-11-19", payload)
            screenOcrRequest().url("https://$host/").post(payload.toRequestBody("application/json; charset=utf-8".toMediaType()))
                .apply { headers.forEach { (name, value) -> header(name, value) } }.build()
        }
        val timed = client.withApiTimeout(settings.apiTimeoutSeconds)
        val agent = endpoint == TencentOcrEndpoint.RECOGNIZE_AGENT
        val lines = timed.newCall(request).readOcrReply("Tencent OCR") { tencentScreenLines(it, json, agent, bitmap.width, bitmap.height) }
        if (agent) logRepository.info(LogRepository.Category.OCR, "Tencent RecognizeAgent: " + lines.size + " text blocks")
        return lines.map { item ->
            val box = item.box
            TextBlock(item.text, Rect(box.left, box.top, box.right, box.bottom), item.score, item.language)
        }
    }

    override fun close() = Unit
}
