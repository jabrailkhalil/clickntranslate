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

internal fun lunaOcrEndpointUrlOrNull(raw: String) = desktopOcrEndpoint(raw)
internal fun lunaOcrHttpHostOrNull(raw: String) = desktopOcrCleartextHost(raw)
internal data class LunaOcrParsedResponse(val engineId: String?, val engineName: String?, val timeCostSeconds: Double?,
                                          val vertical: Boolean, val blocks: List<LunaOcrParsedBlock>)
internal data class LunaOcrParsedBlock(val text: String, val boundingBox: LunaOcrBounds?)
internal data class LunaOcrBounds(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun toRect() = Rect(left, top, right, bottom)
}
internal fun lunaBoundsFromBox(box: JsonElement?) = desktopOcrBounds(box, true, ::LunaOcrBounds)

internal fun parseLunaOcrResponse(raw: String, json: Json = Json): LunaOcrParsedResponse {
    val root = json.ocrObject(raw, "Luna-OCR")
    root["error"].ocrField()?.takeUnless { it.isBlank() }?.let { error("Luna-OCR error: " + it.take(200)) }
    val blocks = buildList {
        for (element in (root["results"] as? JsonArray).orEmpty()) {
            val row = element as? JsonObject ?: continue
            val text = row["text"].ocrField()?.takeIf(String::isNotBlank) ?: continue
            add(LunaOcrParsedBlock(text, lunaBoundsFromBox(row["box"])))
        }
        if (isEmpty()) root["text"].ocrField()?.takeIf(String::isNotBlank)?.let { add(LunaOcrParsedBlock(it, null)) }
    }
    val engine = root["engine"] as? JsonObject
    return LunaOcrParsedResponse(engine?.get("id").ocrField(), engine?.get("name").ocrField(),
        (root["timecost"] as? JsonPrimitive)?.doubleOrNull, (root["vertical"] as? JsonPrimitive)?.booleanOrNull == true, blocks)
}

@Singleton
class LunaOcrEngine @Inject constructor(@ApplicationContext private val appContext: Context,
    private val client: OkHttpClient, private val json: Json, private val settingsRepository: SettingsRepository) : OcrEngine {
    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) = recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val url = checkNotNull(lunaOcrEndpointUrlOrNull(settings.lunaOcrBaseUrl)) { appContext.getString(R.string.err_luna_ocr_no_url) }
        val image = withContext(Dispatchers.Default) { bitmap.encodedOcrPng() }
        val request = screenOcrRequest().url(url).post(image.jsonBody("image")).build()
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request).readOcrReply("Luna-OCR") { raw ->
            val result = parseLunaOcrResponse(raw, json)
            val direction = if (result.vertical) TextOrientation.VERTICAL_RTL else null
            result.blocks.map { block ->
                val bounds = block.boundingBox?.toRect() ?: Rect(0, 0, bitmap.width, bitmap.height)
                TextBlock(block.text, bounds, recognizedLanguage = settings.sourceLang, layoutOrientation = direction)
            }
        }
    }

    override fun close() = Unit
}
