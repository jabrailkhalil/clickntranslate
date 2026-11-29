package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.translate.YoudaoPictureProtocol
import java.io.IOException
import java.security.MessageDigest
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import okhttp3.FormBody
import okhttp3.OkHttpClient
import okhttp3.RequestBody
import okio.Buffer
import okio.BufferedSink

@Singleton
class YoudaoOcrEngine @Inject constructor(
    @ApplicationContext @Suppress("UNUSED_PARAMETER") appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val settingsRepository: SettingsRepository,
) : OcrEngine {
    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) =
        recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val key = settings.youdaoAppKey.trim()
        val secret = settings.youdaoAppSecret.trim()
        check(key.isNotEmpty() && secret.isNotEmpty()) { "Youdao AppKey / AppSecret is not configured" }
        val form = withContext(Dispatchers.Default) {
            val jpeg = Buffer()
            check(!bitmap.isRecycled && bitmap.compress(Bitmap.CompressFormat.JPEG, 85, jpeg.outputStream()) && jpeg.size > 0) {
                "Youdao OCR could not encode the screenshot"
            }
            val image = jpeg.readByteString().base64()
            buildForm(image, key, secret, settings.sourceLang)
        }
        val body = object : RequestBody() {
            override fun contentType() = form.contentType()
            override fun contentLength() = form.contentLength()
            override fun isOneShot() = true
            override fun writeTo(sink: BufferedSink) = form.writeTo(sink)
        }
        val request = screenOcrRequest().url("https://openapi.youdao.com/ocrapi").post(body).build()
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request).readOcrReply("Youdao OCR") { raw ->
            parseLines(json.ocrObject(raw, "Youdao OCR")).map {
                val b = it.bounds
                TextBlock(it.text, Rect(b.left, b.top, b.right, b.bottom), confidence = 1f, recognizedLanguage = it.language)
            }
        }
    }

    override fun close() = Unit

    companion object {
        private fun buildForm(image: String, key: String, secret: String, language: String): FormBody {
            val salt = UUID.randomUUID().toString()
            val time = (System.currentTimeMillis() / 1000L).toString()
            val encoded = FormBody.Builder().add("q", image).build().encodedValue(0)
            return FormBody.Builder().addEncoded("q", encoded).addEncoded("img", encoded)
                .add("langType", YoudaoPictureProtocol.language(language))
                .add("detectType", "10012").add("imageType", "1").add("docType", "json")
                .add("appKey", key).add("salt", salt).add("curtime", time).add("signType", "v3")
                .add("sign", youdaoV3Sign(key, secret, image, salt, time)).build()
        }

        // v3 truncates in Java UTF-16 units. Image and picture-translation callers share this signer.
        internal fun youdaoV3Sign(appKey: String, appSecret: String, input: String, salt: String, curtime: String): String {
            val sample = if (input.length > 20) input.take(10) + input.length + input.takeLast(10) else input
            val bytes = (appKey + sample + salt + curtime + appSecret).toByteArray(Charsets.UTF_8)
            return try {
                val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
                val alphabet = "0123456789abcdef"
                buildString(digest.size * 2) {
                    for (byte in digest) {
                        val n = byte.toInt() and 255
                        append(alphabet[n ushr 4]); append(alphabet[n and 15])
                    }
                }
            } finally { bytes.fill(0) }
        }

        internal data class RecognizedLine(val text: String, val language: String, val bounds: IntRect)

        internal fun parseLines(reply: JsonObject): List<RecognizedLine> {
            val code = reply["errorCode"].ocrField()
            if (code != "0") throw IOException("Youdao OCR errorCode=" + code?.take(16))
            val regions = (reply["Result"] as? JsonObject)?.get("regions") as? JsonArray ?: return emptyList()
            val fallback = reply["lanFrom"].ocrField() ?: "auto"
            return buildList {
                for (entry in regions) {
                    val region = entry as? JsonObject ?: continue
                    val language = region["lang"].ocrField() ?: fallback
                    for (item in region["lines"] as? JsonArray ?: continue) {
                        val line = item as? JsonObject ?: continue
                        add(RecognizedLine(line["text"].ocrField().orEmpty(), language, bounds(line["boundingBox"].ocrField())))
                    }
                }
            }
        }

        private fun bounds(raw: String?): IntRect {
            val empty = IntRect(0, 0, 0, 0)
            val fields = raw?.split(',', limit = 9) ?: return empty
            val n = if (fields.size >= 8) 8 else if (fields.size == 4) 4 else return empty
            val points = IntArray(n) { fields[it].trim().toIntOrNull() ?: return empty }
            if (n == 4) {
                if (points[2] < 0 || points[3] < 0) return empty
                fun end(first: Int, length: Int) = (first.toLong() + length).coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
                return IntRect(points[0], points[1], end(points[0], points[2]), end(points[1], points[3]))
            }
            return IntRect(minOf(points[0], points[2], points[4], points[6]), minOf(points[1], points[3], points[5], points[7]),
                maxOf(points[0], points[2], points[4], points[6]), maxOf(points[1], points[3], points[5], points[7]))
        }

        internal fun parsePolygonBox(bb: String?): Rect = bounds(bb).let { Rect(it.left, it.top, it.right, it.bottom) }
    }
}
