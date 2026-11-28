package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.withApiTimeout
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.OkHttpClient
import java.util.Locale

internal fun umiOcrEndpointUrlOrNull(raw: String) = desktopOcrEndpoint(raw)
internal fun umiOcrHttpHostOrNull(raw: String) = desktopOcrCleartextHost(raw)

internal fun umiOcrLanguageConfigFor(sourceLang: String): String? {
    val locale = Locale.forLanguageTag(sourceLang.trim().replace('_', '-'))
    val config = when (locale.language) {
        "zh" -> if (locale.script == "Hant" || (locale.script.isEmpty() && locale.country in setOf("HK", "MO", "TW"))) "chinese_cht" else "chinese"
        "ja" -> "japan"
        "en" -> "en"
        "ru" -> "cyrillic"
        "ko" -> "korean"
        else -> return null
    }
    return "models/config_" + config + ".txt"
}

internal data class UmiOcrParsedResponse(val code: Int, val serviceTimeSeconds: Double?,
                                         val blocks: List<UmiOcrParsedBlock>, val message: String?)
internal data class UmiOcrParsedBlock(val text: String, val score: Float, val boundingBox: Rect, val end: String)
internal data class UmiOcrBounds(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun toRect() = Rect(left, top, right, bottom)
}

internal fun umiBoundsFromBox(box: JsonElement?) = desktopOcrBounds(box, false, ::UmiOcrBounds)
internal fun umiRectFromBox(box: JsonElement?) = umiBoundsFromBox(box)?.toRect() ?: Rect()

internal fun parseUmiOcrResponse(raw: String, json: Json = Json): UmiOcrParsedResponse {
    val root = json.ocrObject(raw, "Umi-OCR")
    val code = (root["code"] as? JsonPrimitive)?.intOrNull ?: error("Umi-OCR response missing code")
    val duration = (root["time"] as? JsonPrimitive)?.doubleOrNull
    val data = root["data"]
    if (code == 101) return UmiOcrParsedResponse(code, duration, emptyList(), data.ocrField())
    if (code != 100) error("Umi-OCR error code=$code: " + data.ocrField().orEmpty().take(200))
    val rows = data as? JsonArray ?: error("Umi-OCR expected data array")
    val blocks = rows.mapNotNull { item ->
        val row = item as? JsonObject ?: return@mapNotNull null
        val score = (row["score"] as? JsonPrimitive)?.doubleOrNull?.takeIf { it.isFinite() } ?: 1.0
        UmiOcrParsedBlock(row["text"].ocrField().orEmpty(), score.coerceIn(0.0, 1.0).toFloat(),
            umiRectFromBox(row["box"]), row["end"].ocrField().orEmpty())
    }
    return UmiOcrParsedResponse(code, duration, blocks, null)
}

@Singleton
class UmiOcrEngine @Inject constructor(@ApplicationContext private val appContext: Context,
    private val client: OkHttpClient, private val json: Json, private val settingsRepository: SettingsRepository) : OcrEngine {
    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) = recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val url = checkNotNull(umiOcrEndpointUrlOrNull(settings.umiOcrBaseUrl)) { appContext.getString(R.string.err_umi_ocr_no_url) }
        val options = buildJsonObject {
            umiOcrLanguageConfigFor(settings.sourceLang)?.let { put("ocr.language", it) }
            put("ocr.cls", false)
            put("ocr.limit_side_len", 4320)
            put("tbpu.parser", "none")
            put("data.format", "dict")
        }
        val image = withContext(Dispatchers.Default) { bitmap.encodedOcrPng() }
        val request = screenOcrRequest().url(url).post(image.jsonBody("base64", options)).build()
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request).readOcrReply("Umi-OCR") { raw ->
            parseUmiOcrResponse(raw, json).blocks.map { TextBlock(it.text, it.boundingBox, it.score, settings.sourceLang) }
        }
    }

    override fun close() = Unit
}
