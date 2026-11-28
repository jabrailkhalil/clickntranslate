package dev.clickn.translate.translate

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import android.util.Base64
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.YoudaoOcrEngine
import java.io.ByteArrayOutputStream
import java.util.Locale
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.FormBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okio.BufferedSink

internal object YoudaoPictureProtocol {
    private val languages = setOf("en", "ja", "ko", "fr", "de", "it", "es", "pt", "ru")
    private val sensitiveField = Regex(
        """(?i)("(?:q|appKey|appSecret|sign|context|tranContent)"\s*:\s*)"(?:[^"\\]++|\\.)*+(?:"|$)"""
    )
    private val sensitiveParameter = Regex("""(?i)(\b(?:q|appKey|appSecret|sign)=)[^&\s]+""")

    fun language(tag: String): String {
        val parts = tag.trim().lowercase(Locale.ROOT).replace('_', '-').split('-')
        if (parts.first() == "zh") {
            return if (parts.any { it in setOf("hant", "cht", "tw", "hk", "mo") }) "zh-CHT" else "zh-CHS"
        }
        return parts.first().takeIf(languages::contains) ?: "auto"
    }

    fun bounds(raw: String?, imageWidth: Int, imageHeight: Int): IntRect {
        val empty = IntRect(0, 0, 0, 0)
        val fields = raw?.split(',', limit = 5) ?: return empty
        if (fields.size < 4) return empty
        val values = fields.take(4).map { it.trim().toIntOrNull()?.toLong() ?: return empty }
        val (x, y, width, height) = values
        if (width <= 0 || height <= 0) return empty
        val left = maxOf(x, 0L)
        val top = maxOf(y, 0L)
        val right = minOf(x + width, imageWidth.toLong())
        val bottom = minOf(y + height, imageHeight.toLong())
        return if (left < right && top < bottom) IntRect(left.toInt(), top.toInt(), right.toInt(), bottom.toInt()) else empty
    }

    fun diagnostic(raw: String): String {
        val fields = sensitiveField.replace(raw.take(512)) { it.groupValues[1] + "\"***\"" }
        return sensitiveParameter.replace(fields) { it.groupValues[1] + "***" }.take(200)
    }

    fun connection(code: String?, raw: String): TestResult = when (code) {
        "0" -> TestResult(true, "OK Youdao picture translation is available")
        "411", "412" -> TestResult(true, "OK credentials are valid; the service is temporarily rate limited (errorCode=$code)")
        "108", "109", "202", "203", "205" -> TestResult(false, "Invalid AppKey / secret or signature (errorCode=$code)")
        "110" -> TestResult(false, "Picture translation service is not enabled (errorCode=$code)")
        "111" -> TestResult(false, "Invalid developer account (errorCode=$code)")
        "401" -> TestResult(false, "Account payment required (errorCode=$code)")
        else -> TestResult(false, "errorCode=$code: " + diagnostic(raw))
    }
}

@Singleton
class YoudaoPicTransTranslator @Inject constructor(
    @ApplicationContext @Suppress("UNUSED_PARAMETER") appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
) : Translator {
    override val isEndToEnd: Boolean get() = true

    override suspend fun translate(source: String, settings: Settings): String? =
        throw TranslationException("Youdao picture translation requires an image and does not support plain text")

    override fun translateStream(source: String, settings: Settings): Flow<String> = emptyFlow()

    override suspend fun testConnection(settings: Settings): TestResult = withContext(Dispatchers.IO) {
        try {
            val account = credentials(settings)
            val tiny = Bitmap.createBitmap(2, 2, Bitmap.Config.ARGB_8888)
            val wire = try {
                exchange(tiny, 50, "auto", "zh-CHS", account, settings)
            } finally {
                tiny.recycle()
            }
            when {
                !wire.isSuccess -> TestResult(false, "HTTP " + wire.status + ": " + wire.detail)
                wire.json == null -> TestResult(false, "Response could not be parsed: " + wire.detail)
                else -> YoudaoPictureProtocol.connection(wire.json.field("errorCode"), wire.raw)
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            TestResult(false, failure.message.orEmpty())
        }
    }

    override suspend fun ocrAndTranslate(bitmap: Bitmap, settings: Settings): List<Pair<TextBlock, String>> = withContext(Dispatchers.IO) {
        val account = credentials(settings)
        val wire = exchange(bitmap, 85, YoudaoPictureProtocol.language(settings.sourceLang), YoudaoPictureProtocol.language(settings.targetLang), account, settings)
        if (!wire.isSuccess) throw TranslationException("Youdao picture translation HTTP " + wire.status + ": " + wire.detail)
        val root = wire.json ?: throw TranslationException("Youdao picture translation response could not be parsed: " + wire.detail)
        val code = root.field("errorCode")
        if (code != "0") throw TranslationException("Youdao picture translation errorCode=$code: " + wire.detail)
        val language = root.field("lanFrom")?.trim()?.takeIf(String::isNotEmpty) ?: "auto"
        val regions = root["resRegions"] as? JsonArray ?: return@withContext emptyList()
        regions.mapNotNull { region ->
            val item = region as? JsonObject ?: return@mapNotNull null
            val source = item.field("context").orEmpty().trim()
            val translated = item.field("tranContent").orEmpty().trim()
            if (source.isEmpty() && translated.isEmpty()) return@mapNotNull null
            val area = YoudaoPictureProtocol.bounds(item.field("boundingBox"), bitmap.width, bitmap.height)
            val block = TextBlock(source, Rect(area.left, area.top, area.right, area.bottom), recognizedLanguage = language)
            block to translated
        }
    }

    private class Credentials(val key: String, val secret: String)
    private fun credentials(settings: Settings): Credentials {
        val key = settings.youdaoAppKey.trim()
        val secret = settings.youdaoAppSecret.trim()
        if (key.isEmpty() || secret.isEmpty()) throw TranslationException("Youdao AppKey / AppSecret is not configured")
        return Credentials(key, secret)
    }

    private fun JsonObject.field(name: String): String? = (get(name) as? JsonPrimitive)?.contentOrNull
    private data class Reply(val status: Int, val raw: String, val json: JsonObject?) {
        val isSuccess get() = status in 200..299
        val detail get() = YoudaoPictureProtocol.diagnostic(raw)
    }

    private suspend fun exchange(bitmap: Bitmap, quality: Int, from: String, to: String, account: Credentials, settings: Settings): Reply {
        val owner = currentCoroutineContext()
        owner.ensureActive()
        val bytes = ByteArrayOutputStream()
        if (!bitmap.compress(Bitmap.CompressFormat.JPEG, quality, bytes) || bytes.size() == 0) {
            throw TranslationException("Youdao picture translation could not encode the image")
        }
        owner.ensureActive()
        val image = Base64.encodeToString(bytes.toByteArray(), Base64.NO_WRAP)
        val salt = UUID.randomUUID().toString()
        val time = (System.currentTimeMillis() / 1000L).toString()
        val signature = YoudaoOcrEngine.youdaoV3Sign(account.key, account.secret, image, salt, time)
        val form = FormBody.Builder()
            .add("q", image).add("from", from).add("to", to)
            .add("type", "1").add("docType", "json").add("render", "0")
            .add("appKey", account.key).add("salt", salt).add("curtime", time)
            .add("sign", signature).add("signType", "v3")
            .build()
        // PicTrans bills each upload. A provider error must reach the caller before another attempt.
        val upload = object : RequestBody() {
            override fun contentType() = form.contentType()
            override fun contentLength() = form.contentLength()
            override fun isOneShot() = true
            override fun writeTo(sink: BufferedSink) = form.writeTo(sink)
        }
        val request = Request.Builder().url("https://openapi.youdao.com/ocrtransapi").post(upload).build()
        owner.ensureActive()
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request).executeForTranslation().use { response ->
            val raw = if (response.isSuccessful) response.body?.string().orEmpty() else response.peekBody(2048L).string()
            val obj = if (response.isSuccessful) try {
                json.parseToJsonElement(raw) as? JsonObject
            } catch (_: IllegalArgumentException) {
                null
            } else null
            Reply(response.code, raw, obj)
        }
    }
}
