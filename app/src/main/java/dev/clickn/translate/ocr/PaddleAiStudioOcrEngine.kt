// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dev.clickn.translate.R
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.withApiTimeout
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.io.IOException
import dev.clickn.translate.translate.executeForTranslation
import kotlinx.serialization.json.DecodeSequenceMode
import kotlinx.serialization.json.decodeToSequence
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.HttpUrl.Companion.toHttpUrl
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import timber.log.Timber

internal const val PADDLE_AI_STUDIO_JOBS_URL = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"
internal const val PADDLE_AI_STUDIO_MODEL = "PP-OCRv6"

private const val PADDLE_AI_STUDIO_POLL_INTERVAL_MS = 2_000L
private const val PADDLE_AI_STUDIO_MAX_JPEG_BYTES = 45_000_000

@Singleton
class PaddleAiStudioOcrEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val settingsRepository: SettingsRepository
) : OcrEngine {

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind): List<TextBlock> {
        return recognize(bitmap, kind, settingsRepository.get())
    }

    override suspend fun recognize(
        bitmap: Bitmap,
        kind: OcrEngineKind,
        settings: dev.clickn.translate.data.Settings,
    ): List<TextBlock> {
        val token = settings.paddleAiStudioToken.trim()
        if (token.isBlank()) {
            throw IllegalStateException(appContext.getString(R.string.err_paddle_ai_studio_no_token))
        }

        val timedClient = client.withApiTimeout(settings.apiTimeoutSeconds)
        val jpeg = withContext(Dispatchers.Default) { encodeJpeg(bitmap) }
        Timber.i(
            "PaddleAiStudioOCR submit model=%s image=%dx%d jpegBytes=%d timeout=%ds",
            PADDLE_AI_STUDIO_MODEL,
            bitmap.width,
            bitmap.height,
            jpeg.size,
            settings.apiTimeoutSeconds
        )

        val jobId = submitJob(token, jpeg, timedClient)
        val resultUrl = pollResultUrl(token, jobId, timedClient, settings.apiTimeoutSeconds)
        val blocks = downloadBlocks(resultUrl, timedClient, bitmap.width)
        Timber.i("PaddleAiStudioOCR done jobId=%s blocks=%d", jobId, blocks.size)
        return blocks
    }

    override fun close() {
        // Shared OkHttpClient is owned by DI.
    }

    private suspend fun submitJob(token: String, jpeg: ByteArray, timedClient: OkHttpClient): String =
        withContext(Dispatchers.IO) {
            val body = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("model", PADDLE_AI_STUDIO_MODEL)
                .addFormDataPart("optionalPayload", optionalPayloadJson())
                .addFormDataPart(
                    "file",
                    "clicktranslate.jpg",
                    jpeg.toRequestBody("image/jpeg".toMediaType())
                )
                .build()
            val req = screenOcrRequest()
                .url(PADDLE_AI_STUDIO_JOBS_URL)
                .header("Authorization", "Bearer $token")
                .post(body)
                .build()
            timedClient.newCall(req).readOcrReply("PaddleOCR AI Studio submit") {
                parsePaddleAiStudioSubmitResponse(it, json)
            }
        }

    private suspend fun pollResultUrl(token: String, jobId: String, timedClient: OkHttpClient, timeoutSeconds: Int): String {
        val request = screenOcrRequest().url(paddleAiStudioJobResultUrl(jobId)).header("Authorization", "Bearer $token").build()
        return withTimeoutOrNull(timeoutSeconds.coerceAtLeast(5) * 1000L) {
            var url: String? = null
            while (url == null) {
                val state = timedClient.newCall(request).readOcrReply("PaddleOCR AI Studio poll") {
                    parsePaddleAiStudioJobResponse(it, json)
                }
                when (state.status) {
                    PaddleAiStudioJobStatus.FAILED -> throw IOException("PaddleOCR AI Studio job failed: " + state.errorMessage.orEmpty())
                    PaddleAiStudioJobStatus.DONE -> url = state.jsonUrl?.takeIf(String::isNotBlank)
                        ?: throw IOException("PaddleOCR AI Studio job done without jsonUrl")
                    else -> delay(PADDLE_AI_STUDIO_POLL_INTERVAL_MS)
                }
            }
            url
        } ?: throw IOException("PaddleOCR AI Studio job timeout after ${timeoutSeconds}s")
    }

    private suspend fun downloadBlocks(url: String, timedClient: OkHttpClient, imageWidth: Int): List<TextBlock> =
        withContext(Dispatchers.IO) {
            val request = screenOcrRequest().url(url).build()
            timedClient.newCall(request).executeForTranslation().use { response ->
                if (!response.isSuccessful) throw IOException("PaddleOCR AI Studio result HTTP " + response.code)
                val body = response.body ?: throw IOException("Empty PaddleOCR AI Studio result")
                readPaddleAiResults(body.byteStream(), imageWidth, json)
            }
        }

    private fun encodeJpeg(bitmap: Bitmap): ByteArray {
        var quality = 85
        while (true) {
            val out = ByteArrayOutputStream()
            check(bitmap.compress(Bitmap.CompressFormat.JPEG, quality, out) && out.size() > 0) { "Could not encode OCR image" }
            val bytes = out.toByteArray()
            if (bytes.size <= PADDLE_AI_STUDIO_MAX_JPEG_BYTES || quality <= 35) {
                return bytes
            }
            quality -= 10
        }
    }

    private fun optionalPayloadJson(): String =
        """{"useDocOrientationClassify":false,"useDocUnwarping":false,"useTextlineOrientation":false}"""
}

internal enum class PaddleAiStudioJobStatus {
    PENDING,
    RUNNING,
    DONE,
    FAILED
}

internal data class PaddleAiStudioJobState(
    val status: PaddleAiStudioJobStatus,
    val jsonUrl: String? = null,
    val errorMessage: String? = null
)

internal fun paddleAiStudioJobResultUrl(jobId: String): String =
    "$PADDLE_AI_STUDIO_JOBS_URL/${jobId.trim()}"

internal fun parsePaddleAiStudioSubmitResponse(
    raw: String,
    json: Json = Json { ignoreUnknownKeys = true }
): String {
    val root = parseJsonObject(raw, "submit")
    ensurePaddleAiStudioCodeSuccess(root, raw)
    val jobId = root.objectAt("data")?.stringAt("jobId") ?: root.stringAt("jobId")
    return jobId?.takeIf { it.isNotBlank() }
        ?: throw RuntimeException("PaddleOCR AI Studio submit missing jobId: ${raw.take(200)}")
}

internal fun parsePaddleAiStudioJobResponse(
    raw: String,
    json: Json = Json { ignoreUnknownKeys = true }
): PaddleAiStudioJobState {
    val root = parseJsonObject(raw, "job")
    ensurePaddleAiStudioCodeSuccess(root, raw)
    val data = root.objectAt("data") ?: root
    return when (val state = data.stringAt("state")?.lowercase()) {
        "pending" -> PaddleAiStudioJobState(PaddleAiStudioJobStatus.PENDING)
        "running" -> PaddleAiStudioJobState(PaddleAiStudioJobStatus.RUNNING)
        "done" -> {
            val jsonUrl = data.objectAt("resultUrl")?.stringAt("jsonUrl") ?: data.stringAt("jsonUrl")
            PaddleAiStudioJobState(PaddleAiStudioJobStatus.DONE, jsonUrl = jsonUrl)
        }
        "failed" -> PaddleAiStudioJobState(
            PaddleAiStudioJobStatus.FAILED,
            errorMessage = data.stringAt("errorMsg") ?: root.stringAt("msg")
        )
        else -> throw RuntimeException("PaddleOCR AI Studio unknown job state '$state': ${raw.take(200)}")
    }
}

internal fun parsePaddleAiStudioOcrBlocks(
    raw: String,
    imageWidth: Int,
    json: Json = Json { ignoreUnknownKeys = true }
): List<TextBlock> {
    return readPaddleAiResults(raw.byteInputStream(), imageWidth, json)
}

private data class PaddleAiStudioParsedLine(val text: String, val rect: Rect?, val confidence: Float)

private fun readPaddleAiResults(source: InputStream, width: Int, json: Json): List<TextBlock> = buildList {
    // The endpoint returns both ordinary JSON (possibly pretty-printed) and JSON Lines.
    // Parse one top-level value at a time without retaining the entire download and all pages.
    val documents = json.decodeToSequence<JsonElement>(source, DecodeSequenceMode.WHITESPACE_SEPARATED)
    try {
        for (document in documents) {
            val pages = if (document is JsonArray) document else listOf(document)
            for (page in pages) for (line in parseResultElement(page)) {
                val top = 80 + size * 60
                val box = line.rect ?: Rect(0, top, width.coerceAtLeast(1), top + 60)
                add(TextBlock(line.text, box, confidence = line.confidence, recognizedLanguage = "auto"))
            }
        }
    } catch (failure: IllegalArgumentException) {
        throw IllegalStateException("PaddleOCR AI Studio result parse failed", failure)
    }
}

private fun parseResultElement(element: JsonElement): List<PaddleAiStudioParsedLine> =
    findOcrResultItems(element).flatMap { item -> parseOcrResultItem(item) }

private fun findOcrResultItems(element: JsonElement?): List<JsonElement> {
    val obj = element as? JsonObject ?: return emptyList()
    when (val direct = obj["ocrResults"]) {
        is JsonArray -> return direct.toList()
        is JsonObject -> return listOf(direct)
        else -> Unit
    }
    if (obj["prunedResult"] != null || obj["rec_texts"] != null || obj["text"] != null) {
        return listOf(obj)
    }
    listOf("result", "data", "results").forEach { key ->
        val nested = obj[key]
        val found = when (nested) {
            is JsonArray -> nested.flatMap { findOcrResultItems(it) }
            else -> findOcrResultItems(nested)
        }
        if (found.isNotEmpty()) return found
    }
    return emptyList()
}

private fun parseOcrResultItem(element: JsonElement): List<PaddleAiStudioParsedLine> {
    val obj = element as? JsonObject ?: return emptyList()
    val pruned = obj.objectAt("prunedResult") ?: obj
    val texts = pruned.stringListAt("rec_texts", "texts", "words")
        ?: pruned.stringAt("rec_text", "text", "words")?.let(::listOf)
        ?: obj.stringAt("text", "words")?.let(::listOf)
        ?: return emptyList()
    val scores = pruned.numberListAt("rec_scores", "scores", "confidences").orEmpty()
    val boxes = pruned.arrayAt("rec_boxes", "rec_polys", "dt_polys", "polys", "boxes")
    return texts.mapIndexedNotNull { index, text ->
        val cleanText = text?.trim().orEmpty()
        if (cleanText.isEmpty()) return@mapIndexedNotNull null
        PaddleAiStudioParsedLine(
            text = cleanText,
            rect = boxes?.getOrNull(index)?.toRectOrNull(),
            confidence = scores.getOrNull(index)?.toFloat() ?: 1f
        )
    }
}

private fun parseJsonObject(raw: String, label: String): JsonObject =
    runCatching { Json.parseToJsonElement(raw).asObjectOrNull() }.getOrNull()
        ?: throw RuntimeException("PaddleOCR AI Studio $label parse failed: ${raw.take(200)}")

private fun ensurePaddleAiStudioCodeSuccess(root: JsonObject, raw: String) {
    val code = root.intAt("code") ?: root.intAt("errorCode")
    if (code != null && code != 0) {
        val message = root.stringAt("msg", "errorMsg").orEmpty()
        throw RuntimeException("PaddleOCR AI Studio code=$code: ${message.ifBlank { raw.take(200) }}")
    }
}

private fun JsonObject.objectAt(name: String): JsonObject? =
    this[name].asObjectOrNull()

private fun JsonObject.stringAt(vararg names: String): String? =
    names.asSequence()
        .mapNotNull { name -> this[name].asStringOrNull() }
        .firstOrNull()

private fun JsonObject.intAt(name: String): Int? =
    this[name].asStringOrNull()?.toIntOrNull()

private fun JsonObject.stringListAt(vararg names: String): List<String?>? =
    names.asSequence()
        .mapNotNull { name ->
            when (val value = this[name]) {
                is JsonArray -> value.map { it.asStringOrNull() }
                is JsonPrimitive -> value.contentOrNull?.let(::listOf)
                else -> null
            }
        }
        .firstOrNull()

private fun JsonObject.numberListAt(vararg names: String): List<Double?>? =
    names.asSequence()
        .mapNotNull { name ->
            when (val value = this[name]) {
                is JsonArray -> value.map { it.asStringOrNull()?.toDoubleOrNull()?.takeIf(Double::isFinite) }
                is JsonPrimitive -> value.contentOrNull?.toDoubleOrNull()?.let(::listOf)
                else -> null
            }
        }
        .firstOrNull()

private fun JsonObject.arrayAt(vararg names: String): JsonArray? =
    names.asSequence()
        .mapNotNull { name -> this[name] as? JsonArray }
        .firstOrNull()

private fun JsonElement?.asObjectOrNull(): JsonObject? = this as? JsonObject

private fun JsonElement?.asStringOrNull(): String? =
    (this as? JsonPrimitive)?.contentOrNull

private fun JsonElement.toRectOrNull(): Rect? {
    val nums = flattenNumbers(this)
    if (nums.size >= 8) {
        val xs = nums.filterIndexed { index, _ -> index % 2 == 0 }
        val ys = nums.filterIndexed { index, _ -> index % 2 == 1 }
        return rectFromBounds(xs.minOrNull(), ys.minOrNull(), xs.maxOrNull(), ys.maxOrNull())
    }
    if (nums.size >= 4) {
        return rectFromBounds(nums[0], nums[1], nums[2], nums[3])
    }
    return null
}

private fun flattenNumbers(element: JsonElement): List<Double> = when (element) {
    is JsonArray -> element.flatMap { flattenNumbers(it) }
    is JsonPrimitive -> element.contentOrNull?.toDoubleOrNull()?.let(::listOf).orEmpty()
    else -> emptyList()
}

private fun rectFromBounds(left: Double?, top: Double?, right: Double?, bottom: Double?): Rect? {
    if (left?.isFinite() != true || top?.isFinite() != true || right?.isFinite() != true || bottom?.isFinite() != true) return null
    val l = minOf(left, right).roundToInt()
    val t = minOf(top, bottom).roundToInt()
    val r = maxOf(left, right).roundToInt()
    val b = maxOf(top, bottom).roundToInt()
    return Rect(l, t, r, b).takeIf { r > l && b > t }
}
