package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.BaiduOcrEndpoint
import dev.clickn.translate.data.BaiduOcrLanguage
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.withApiTimeout
import java.io.ByteArrayOutputStream
import java.util.Base64
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.FormBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient

internal fun baiduLanguageTypeFor(endpoint: BaiduOcrEndpoint, configuredLanguage: BaiduOcrLanguage): String? =
    when (endpoint) {
        BaiduOcrEndpoint.WEBIMAGE -> null
        else -> if (configuredLanguage.supportedOn(endpoint)) configuredLanguage.code else BaiduOcrLanguage.CHN_ENG.code
    }

/** Projects both edges, rounding outwards so a narrow annotation survives a change of raster size. */
internal fun ocrProjectedEdge(value: Long, encodedExtent: Int, originalExtent: Int, end: Boolean): Int {
    require(encodedExtent > 0 && originalExtent > 0)
    val scaled = value.coerceIn(0L, encodedExtent.toLong()) * originalExtent
    return ((scaled + if (end) encodedExtent - 1L else 0L) / encodedExtent).toInt()
}

/** Preserve the original 60-pixel line spacing on large captures and fit the stack on short ones. */
internal fun ocrFallbackBand(index: Int, count: Int, height: Int): IntRange {
    require(height > 0 && index in 0 until count)
    if (80L + 60L * count <= height) {
        val top = 80 + index * 60
        return top until top + 60
    }
    val top = (index.toLong() * height / count).toInt()
    val bottom = ((index + 1L) * height / count).toInt().coerceAtLeast(top + 1)
    return top until bottom
}

private class BaiduImage(val data: String, val width: Int, val height: Int)
private class BaiduSession(val account: String, val secret: String, val token: String, val validUntil: Long)

@Singleton
class BaiduOcrEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val settingsRepository: SettingsRepository,
) : OcrEngine {
    private val issuer = Mutex()
    private var generation = 0L
    private var session: BaiduSession? = null

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind) = recognize(bitmap, kind, settingsRepository.get())

    override suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind, settings: Settings): List<TextBlock> {
        val account = settings.baiduOcrApiKey
        val secret = settings.baiduOcrSecretKey
        check(account.isNotBlank() && secret.isNotBlank()) { appContext.getString(R.string.err_baidu_no_keys) }
        val timed = client.withApiTimeout(settings.apiTimeoutSeconds)
        val choice = settings.baiduOcrEndpoint
        var access = authorize(timed, account, secret)
        val sent = withContext(Dispatchers.Default) { encode(bitmap) }
        val form = FormBody.Builder().add("image", sent.data)
        baiduLanguageTypeFor(choice, settings.baiduOcrLanguage)?.let { form.add("language_type", it) }
        val body = form.build()
        val endpoint = "https://aip.baidubce.com/rest/2.0/ocr/v1/".toHttpUrl().newBuilder().addPathSegment(choice.path).build()
        for (attempt in 0..1) {
            val url = endpoint.newBuilder().addQueryParameter("access_token", access.token).build()
            val request = screenOcrRequest().url(url).post(body).build()
            val reply = timed.newCall(request).readOcrReply("Baidu OCR") { json.ocrObject(it, "Baidu OCR") }
            val code = (reply["error_code"] as? JsonPrimitive)?.intOrNull ?: 0
            if (code == 0) return blocks(reply, sent, bitmap.width, bitmap.height)
            if (code != 110 && code != 111) error("Baidu OCR " + code + ": " + reply["error_msg"].ocrField().orEmpty().take(200))
            synchronized(this) { if (session === access) session = null }
            if (attempt == 0) access = authorize(timed, account, secret)
        }
        error("Baidu OCR authorization expired")
    }

    private suspend fun authorize(http: OkHttpClient, account: String, secret: String): BaiduSession = issuer.withLock {
        val now = TimeUnit.NANOSECONDS.toMillis(System.nanoTime())
        val epoch = synchronized(this) {
            session?.takeIf { it.account == account && it.secret == secret && now < it.validUntil }?.let { return@withLock it }
            generation
        }
        val url = "https://aip.baidubce.com/oauth/2.0/token".toHttpUrl().newBuilder()
            .addQueryParameter("grant_type", "client_credentials").addQueryParameter("client_id", account)
            .addQueryParameter("client_secret", secret).build()
        val request = screenOcrRequest().url(url).post(FormBody.Builder().build()).build()
        val data = http.newCall(request).readOcrReply("Baidu authorization") { json.ocrObject(it, "Baidu authorization") }
        val token = data["access_token"].ocrField()?.takeIf { it.isNotBlank() } ?: error("Baidu authorization failed")
        val seconds = (data["expires_in"] as? JsonPrimitive)?.longOrNull ?: 0L
        val lifespan = seconds.coerceIn(0L, 366L * 86400) * 1000L
        val granted = BaiduSession(account, secret, token, now + lifespan - minOf(60_000L, lifespan / 10))
        synchronized(this) { if (epoch == generation) session = granted }
        granted
    }

    private fun blocks(root: JsonObject, sent: BaiduImage, width: Int, height: Int): List<TextBlock> {
        val rows = (root["words_result"] as? JsonArray).orEmpty()
        return rows.mapIndexedNotNull { index, element ->
            val row = element as? JsonObject ?: return@mapIndexedNotNull null
            val text = row["words"].ocrField()?.takeIf { it.isNotBlank() } ?: return@mapIndexedNotNull null
            val loc = row["location"] as? JsonObject
            fun coord(name: String) = (loc?.get(name) as? JsonPrimitive)?.intOrNull
            val x = coord("left"); val y = coord("top")
            val w = coord("width"); val h = coord("height")
            val rect = if (x != null && y != null && w != null && h != null && w > 0 && h > 0) {
                Rect(ocrProjectedEdge(x.toLong(), sent.width, width, false),
                    ocrProjectedEdge(y.toLong(), sent.height, height, false),
                    ocrProjectedEdge(x.toLong() + w, sent.width, width, true),
                    ocrProjectedEdge(y.toLong() + h, sent.height, height, true)).takeUnless { it.isEmpty }
            } else null
            val onScreen = rect ?: ocrFallbackBand(index, rows.size, height).let { Rect(0, it.first, width, it.last + 1) }
            TextBlock(text, onScreen, recognizedLanguage = "auto")
        }
    }

    private fun encode(input: Bitmap): BaiduImage {
        check(!input.isRecycled)
        val scale = minOf(1.0, 4096.0 / maxOf(input.width, input.height))
        var width = (input.width * scale).toInt().coerceAtLeast(15)
        var height = (input.height * scale).toInt().coerceAtLeast(15)
        val stream = ByteArrayOutputStream()
        while (true) {
            val resized = if (width == input.width && height == input.height) input else Bitmap.createScaledBitmap(input, width, height, true)
            try {
                val image = if (resized.config == Bitmap.Config.HARDWARE) resized.copy(Bitmap.Config.ARGB_8888, false) else resized
                try {
                    for (quality in 85 downTo 25 step 15) {
                        stream.reset()
                        check(image.compress(Bitmap.CompressFormat.JPEG, quality, stream)) { "Could not encode OCR input" }
                        if (((stream.size().toLong() + 2) / 3) * 4 <= 3_500_000) {
                            return BaiduImage(Base64.getEncoder().encodeToString(stream.toByteArray()), width, height)
                        }
                    }
                } finally { if (image !== resized) image.recycle() }
            } finally { if (resized !== input) resized.recycle() }
            check(width > 15 || height > 15) { "OCR input exceeds the service limit" }
            width = maxOf(15, width * 3 / 4)
            height = maxOf(15, height * 3 / 4)
        }
    }

    override fun close() {
        synchronized(this) { generation++; session = null }
    }
}
