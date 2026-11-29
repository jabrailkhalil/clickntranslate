// Modified for Click'n'Translate on October 3, 2026.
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
import dev.clickn.translate.translate.executeForTranslation
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.*
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

internal const val PADDLE_AI_STUDIO_JOBS_URL = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"
internal const val PADDLE_AI_STUDIO_MODEL = "PP-OCRv6"

@Singleton
class PaddleAiStudioOcrEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val settingsRepository: SettingsRepository,
) : OcrEngine {
    override fun close() = Unit

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind): List<TextBlock> =
        recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val token = settings.paddleAiStudioToken.trim()
        check(token.isNotEmpty()) { appContext.getString(R.string.err_paddle_ai_studio_no_token) }
        val http = client.withApiTimeout(settings.apiTimeoutSeconds)
        val width = bitmap.width
        val job = http.newCall(submission(bitmap, token)).readOcrReply("PaddleOCR AI Studio submit") {
            parsePaddleAiStudioSubmitResponse(it, json)
        }
        val poll = screenOcrRequest().url(paddleAiStudioJobResultUrl(job)).header("Authorization", "Bearer $token").build()
        val timeout = settings.apiTimeoutSeconds.coerceAtLeast(5) * 1000L
        val location = withTimeoutOrNull(timeout) { waitForResult(http, poll) }
            ?: throw IOException("PaddleOCR AI Studio job timeout after ${settings.apiTimeoutSeconds}s")

        // Result objects are hosted separately; they receive no job credential.
        return withContext(Dispatchers.IO) {
            http.newCall(screenOcrRequest().url(location).build()).executeForTranslation().use { reply ->
                if (!reply.isSuccessful) throw IOException("PaddleOCR AI Studio result HTTP ${reply.code}")
                val data = reply.body ?: throw IOException("PaddleOCR AI Studio result was empty")
                decodePages(data.byteStream(), width, json)
            }
        }
    }

    private suspend fun submission(bitmap: Bitmap, token: String): Request = withContext(Dispatchers.Default) {
        val image = ByteArrayOutputStream()
        // Reuse the backing buffer between encoding attempts, copying only the accepted size.
        for (quality in 85 downTo 35 step 10) {
            currentCoroutineContext().ensureActive()
            image.reset()
            check(bitmap.compress(Bitmap.CompressFormat.JPEG, quality, image) && image.size() > 0) {
                "Could not encode OCR image"
            }
            if (image.size() <= 45_000_000) break
        }
        val options = buildJsonObject {
            for (option in listOf("useDocOrientationClassify", "useDocUnwarping", "useTextlineOrientation")) {
                put(option, false)
            }
        }
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("model", PADDLE_AI_STUDIO_MODEL)
            .addFormDataPart("file", "clicktranslate.jpg", image.toByteArray().toRequestBody("image/jpeg".toMediaType()))
            .addFormDataPart("optionalPayload", options.toString()).build()
        screenOcrRequest().url(PADDLE_AI_STUDIO_JOBS_URL).header("Authorization", "Bearer $token").post(form).build()
    }

    private suspend fun waitForResult(http: OkHttpClient, poll: Request): String {
        while (true) {
            val reply = http.newCall(poll).readOcrReply("PaddleOCR AI Studio poll") { parsePaddleAiStudioJobResponse(it, json) }
            when (reply.status) {
                PaddleAiStudioJobStatus.DONE -> return reply.jsonUrl?.takeIf { it.isNotBlank() }
                    ?: throw IOException("PaddleOCR AI Studio job done without jsonUrl")
                PaddleAiStudioJobStatus.FAILED -> throw IOException("PaddleOCR AI Studio job failed: ${reply.errorMessage.orEmpty()}")
                PaddleAiStudioJobStatus.PENDING, PaddleAiStudioJobStatus.RUNNING -> delay(2_000L)
            }
        }
    }
}

internal enum class PaddleAiStudioJobStatus { PENDING, RUNNING, DONE, FAILED }
internal data class PaddleAiStudioJobState(val status: PaddleAiStudioJobStatus, val jsonUrl: String? = null,
                                           val errorMessage: String? = null)

internal fun paddleAiStudioJobResultUrl(jobId: String): String {
    val id = jobId.trim()
    require(id.isNotEmpty() && id != "." && id != "..") { "Invalid OCR job ID" }
    return PADDLE_AI_STUDIO_JOBS_URL.toHttpUrl().newBuilder().addPathSegment(id).build().toString()
}

private fun JsonElement?.value() = (this as? JsonPrimitive)?.contentOrNull
private fun JsonObject.field(vararg names: String): String? = names.firstNotNullOfOrNull { get(it).value() }

private fun envelope(raw: String, json: Json): JsonObject {
    val message = json.parseToJsonElement(raw) as? JsonObject ?: error("Invalid PaddleOCR AI Studio job response")
    val code = message.field("code")?.toIntOrNull() ?: message.field("errorCode")?.toIntOrNull() ?: 0
    check(code == 0) { "PaddleOCR AI Studio code=$code: ${message.field("msg","errorMsg").orEmpty().take(200)}" }
    return message
}

internal fun parsePaddleAiStudioSubmitResponse(raw: String, json: Json = Json): String {
    val reply = envelope(raw, json)
    val id = (reply["data"] as? JsonObject)?.field("jobId") ?: reply.field("jobId")
    return id?.takeUnless { it.isBlank() } ?: error("PaddleOCR AI Studio submit missing jobId")
}

internal fun parsePaddleAiStudioJobResponse(raw: String, json: Json = Json): PaddleAiStudioJobState {
    val reply = envelope(raw, json)
    val job = reply["data"] as? JsonObject ?: reply
    val state = PaddleAiStudioJobStatus.entries.firstOrNull { it.name.equals(job.field("state"), ignoreCase = true) }
        ?: error("PaddleOCR AI Studio unknown job state")
    val location = if (state == PaddleAiStudioJobStatus.DONE) {
        (job["resultUrl"] as? JsonObject)?.field("jsonUrl") ?: job.field("jsonUrl")
    } else null
    val message = if (state == PaddleAiStudioJobStatus.FAILED) job.field("errorMsg") ?: reply.field("msg") else null
    return PaddleAiStudioJobState(state, location, message)
}

internal fun parsePaddleAiStudioOcrBlocks(raw: String, imageWidth: Int, json: Json = Json): List<TextBlock> =
    decodePages(raw.byteInputStream(), imageWidth, json)

/** Some provider versions wrap the same page several times under result/data/results. Prefer the first populated wrapper. */
private fun resultPages(element: JsonElement): List<JsonObject> {
    if (element is JsonArray) return element.flatMap(::resultPages)
    val page = element as? JsonObject ?: return emptyList()
    when (val entries = page["ocrResults"]) {
        is JsonObject -> return listOf(entries)
        is JsonArray -> return entries.filterIsInstance<JsonObject>()
        else -> Unit
    }
    if (listOf("prunedResult", "rec_texts", "text", "texts", "words", "rec_text").any(page::containsKey)) return listOf(page)
    for (key in listOf("result","data","results")) {
        val children = page[key]?.let(::resultPages).orEmpty()
        if (children.isNotEmpty()) return children
    }
    return emptyList()
}

private fun JsonObject.column(vararg names: String): List<JsonElement>? {
    for (name in names) when (val node = get(name)) {
        is JsonArray -> return node
        is JsonPrimitive -> if (node !== JsonNull) return listOf(node)
        else -> Unit
    }
    return null
}

private fun decodePages(input: InputStream, width: Int, json: Json): List<TextBlock> = buildList {
    try {
        for (document in json.decodeToSequence<JsonElement>(input, DecodeSequenceMode.WHITESPACE_SEPARATED)) {
            for (outer in resultPages(document)) {
                val page = outer["prunedResult"] as? JsonObject ?: outer
                val texts = page.column("rec_texts","texts","words","rec_text","text")
                    ?: outer.column("text","words") ?: continue
                val scores = page.column("rec_scores","scores","confidences")
                val geometry = page.column("rec_boxes","rec_polys","dt_polys","polys","boxes")
                for ((row, cell) in texts.withIndex()) {
                    val text = cell.value()?.trim().orEmpty()
                    if (text.isEmpty()) continue
                    val box = geometry?.getOrNull(row)?.let(::decodeGeometry) ?: run {
                        val y = 80 + size * 60
                        Rect(0, y, maxOf(1, width), y + 60)
                    }
                    val confidence = scores?.getOrNull(row).value()?.toFloatOrNull()?.takeIf(Float::isFinite) ?: 1f
                    add(TextBlock(text, box, confidence = confidence, recognizedLanguage = "auto"))
                }
            }
        }
    } catch (error: IllegalArgumentException) {
        throw IllegalStateException("PaddleOCR AI Studio result parse failed", error)
    }
}

private fun decodeGeometry(value: JsonElement): Rect? {
    val coordinates = ArrayList<Double>(8)
    val pending = ArrayDeque<JsonElement>()
    pending.addLast(value)
    while (pending.isNotEmpty()) {
        when (val node = pending.removeLast()) {
            is JsonArray -> for (index in node.indices.reversed()) pending.addLast(node[index])
            else -> coordinates += node.value()?.toDoubleOrNull()?.takeIf(Double::isFinite) ?: return null
        }
    }
    if (coordinates.size < 4) return null
    val count = if (coordinates.size < 8) 4 else coordinates.size
    if (count % 2 != 0) return null
    var minX = Double.POSITIVE_INFINITY
    var minY = Double.POSITIVE_INFINITY
    var maxX = Double.NEGATIVE_INFINITY
    var maxY = Double.NEGATIVE_INFINITY
    for (i in 0 until count step 2) {
        minX = minOf(minX, coordinates[i])
        maxX = maxOf(maxX, coordinates[i])
        minY = minOf(minY, coordinates[i+1])
        maxY = maxOf(maxY, coordinates[i+1])
    }
    val l = minX.roundToInt()
    val t = minY.roundToInt()
    val r = maxX.roundToInt()
    val b = maxY.roundToInt()
    return if (l < r && t < b) Rect(l, t, r, b) else null
}
