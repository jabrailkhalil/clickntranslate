package dev.clickn.translate.translate

import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.defaultTranslationTarget
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.util.TencentSigner
import java.math.BigDecimal
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

@Singleton
class TencentTranslator @Inject constructor(
    @ApplicationContext @Suppress("UNUSED_PARAMETER") appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    override val prefersBatch: Boolean get() = true

    private data class Route(val source: String, val target: String, val region: String) {
        constructor(settings: Settings) : this(
            languageCode(settings.sourceLang, "auto"),
            languageCode(settings.targetLang, defaultTranslationTarget()),
            settings.tencentRegion.trim().ifEmpty { "ap-guangzhou" },
        )
    }

    override suspend fun translate(source: String, settings: Settings): String? =
        if (source.isBlank()) null else translateBatch(listOf(source), settings).single()

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> {
        if (sources.isEmpty()) return emptyList()
        if (!hasCredentials(settings)) throw TranslationException("Tencent SecretId / SecretKey is not configured (shared with OCR settings)")

        val route = Route(settings)
        val profile = cache.key(route.source, "tencent", route.target,
            listOf(route.region, settings.tencentSecretId, settings.tencentSecretKey).joinToString("\u0000"))
        fun key(text: String) = cache.key(text, "tencent", route.target, profile)

        val results = MutableList<String?>(sources.size) { null }
        val missing = linkedMapOf<String, MutableList<Int>>()
        for ((index, input) in sources.withIndex()) {
            val text = input.trim()
            if (text.isEmpty()) continue
            val hit = cache.get(key(text), settings)
            if (hit != null) results[index] = hit else missing.getOrPut(text) { mutableListOf() }.add(index)
        }

        fun store(text: String, translated: String) {
            cache.put(key(text), translated, settings)
            for (position in missing.getValue(text)) results[position] = translated
        }

        val group = mutableListOf<String>()
        var characters = 0
        suspend fun sendGroup() {
            val translations = translateGroup(group, route, settings)
            for ((index, text) in group.withIndex()) {
                val value = translations.getOrNull(index) ?: continue
                store(text, value)
            }
            group.clear()
            characters = 0
        }
        for (text in missing.keys) {
            if (group.isNotEmpty() && text.length > MAX_BATCH_CHARACTERS - characters) sendGroup()
            if (text.length > MAX_BATCH_CHARACTERS) {
                translateLong(text, route, settings)?.let { store(text, it) }
            } else {
                group.add(text)
                characters += text.length
            }
        }
        if (group.isNotEmpty()) sendGroup()
        return results
    }

    private suspend fun translateLong(text: String, route: Route, settings: Settings): String? {
        val translated = StringBuilder()
        var start = 0
        while (start < text.length) {
            var end = start + minOf(MAX_BATCH_CHARACTERS, text.length - start)
            if (end < text.length) {
                if (text[end - 1].isHighSurrogate() && text[end].isLowSurrogate()) end--
                val candidates = end downTo start + MAX_BATCH_CHARACTERS / 2
                end = candidates.firstOrNull { text[it - 1] in ".?!。！？\n" }
                    ?: candidates.firstOrNull { text[it - 1].isWhitespace() }
                    ?: end
            }
            val part = text.substring(start, end)
            val words = part.trim()
            if (words.isEmpty()) {
                translated.append(part)
            } else {
                val value = translateGroup(listOf(words), route, settings).firstOrNull() ?: return null
                translated.append(part.takeWhile(Char::isWhitespace)).append(value)
                    .append(part.takeLastWhile(Char::isWhitespace))
            }
            start = end
        }
        return translated.toString()
    }

    private suspend fun translateGroup(texts: List<String>, route: Route, settings: Settings): List<String> {
        val payload = buildJsonObject {
            put("Source", route.source)
            put("Target", route.target)
            put("ProjectId", 0)
            putJsonArray("SourceTextList") { texts.forEach { add(it) } }
        }.toString()
        return request("tmt", "TextTranslateBatch", "2018-03-21", route.region, payload, settings) { raw ->
            val reply = try {
                json.decodeFromString<TmtEnvelope>(raw).response
            } catch (malformed: SerializationException) {
                throw TranslationException("Tencent TMT response could not be parsed: " + raw.take(200), malformed)
            } ?: throw TranslationException("Tencent TMT returned an empty response")
            reply.error?.let { throw it.asException() }
            reply.translations.orEmpty().map(String::trim)
        }
    }

    override suspend fun testConnection(settings: Settings): TestResult {
        if (!hasCredentials(settings)) return TestResult(false, "Tencent SecretId / SecretKey is missing (configure it in OCR settings)")
        return try {
            // A previously successful sample cannot establish that the current key still works.
            val sample = translateGroup(listOf("hello"), Route(settings), settings).firstOrNull()
            if (sample.isNullOrBlank()) return TestResult(false, "Empty response")
            val balance = try {
                balance(settings)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                null
            }
            val preview = sample.take(40)
            TestResult(true, if (balance == null) "OK sample: $preview (balance access is optional)"
                else "OK balance: ¥" + "%.2f".format(balance) + "; sample: $preview")
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            TestResult(false, failure.message ?: failure.javaClass.simpleName)
        }
    }

    private suspend fun balance(settings: Settings): BigDecimal? =
        request("billing", "DescribeAccountBalance", "2018-07-09", "", "{}", settings) { raw ->
            val reply = json.parseToJsonElement(raw).jsonObject["Response"]?.jsonObject ?: return@request null
            if (reply["Error"] != null) return@request null
            // Tencent Billing returns both fields in fen (one hundredth of a yuan).
            val cents = sequenceOf("RealBalance", "Balance")
                .mapNotNull { reply[it]?.jsonPrimitive?.contentOrNull }
                .filter { it.length <= 36 }
                .mapNotNull(String::toBigDecimalOrNull)
                .firstOrNull { it.scale() in -12..18 }
            cents?.movePointLeft(2)
        }

    private suspend fun <T> request(
        service: String,
        action: String,
        version: String,
        region: String,
        payload: String,
        settings: Settings,
        decode: (String) -> T,
    ): T {
        val host = "$service.tencentcloudapi.com"
        val headers = TencentSigner.signTc3(settings.tencentSecretId.trim(), settings.tencentSecretKey.trim(),
            service, host, region, action, version, payload)
        val request = Request.Builder().url("https://$host/").post(payload.toRequestBody(JSON_MEDIA_TYPE))
        headers.forEach { (name, value) -> request.header(name, value) }
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request.build())
            .awaitTranslationPayload(onHttpError = { status, raw ->
                TranslationException("Tencent TMT HTTP $status: " + raw.take(200))
            }, parse = decode)
    }

    companion object {
        private const val MAX_BATCH_CHARACTERS = 2_000
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()

        private fun hasCredentials(settings: Settings) =
            settings.tencentSecretId.isNotBlank() && settings.tencentSecretKey.isNotBlank()

        private fun languageCode(tag: String, fallback: String): String {
            val value = tag.trim().lowercase().takeUnless { it.isEmpty() || it == "auto" } ?: fallback.lowercase()
            return when (value) {
                "zh-tw", "zh-hk", "zh-hant" -> "zh-TW"
                else -> value.substringBefore('-')
            }
        }
    }
}

@Serializable
private data class TmtEnvelope(@SerialName("Response") val response: TmtReply? = null)

@Serializable
private data class TmtReply(
    @SerialName("Source") val source: String? = null,
    @SerialName("Target") val target: String? = null,
    @SerialName("TargetTextList") val translations: List<String>? = null,
    @SerialName("RequestId") val requestId: String? = null,
    @SerialName("Error") val error: TmtError? = null,
)

@Serializable
private data class TmtError(
    @SerialName("Code") val code: String? = null,
    @SerialName("Message") val message: String? = null,
) {
    fun asException(): TranslationException {
        val hint = when {
            code?.startsWith("AuthFailure") == true -> "Check your SecretId / SecretKey and the QcloudTMTFullAccess policy."
            code == "FailedOperation.UserNotRegistered" -> "Enable the translation service at https://console.cloud.tencent.com/tmt and retry."
            code == "FailedOperation.ServiceIsolate" -> "Check your account balance and TMT service status in the Tencent console."
            code == "RequestLimitExceeded" -> "Request rate limit exceeded. Retry later."
            else -> null
        }
        val reason = "Tencent translation " + (code ?: "UnknownError") + ": " + (message ?: "No message")
        return TranslationException(if (hint == null) reason else reason + "\n→ " + hint)
    }
}
