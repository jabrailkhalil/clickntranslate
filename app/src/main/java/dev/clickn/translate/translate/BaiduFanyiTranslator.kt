package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.defaultTranslationTarget
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.util.lowercaseHex
import java.security.MessageDigest
import java.util.Locale
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.FormBody
import okhttp3.OkHttpClient
import okhttp3.Request

internal object BaiduFanyiBatchPolicy {
    const val MAX_QUERY_BYTES = 6_000

    // The provider interprets every LF as the start of a separate result.
    fun singleLine(source: String): String {
        if ('\n' !in source && '\r' !in source) return source.trim()
        return source.lineSequence().map(String::trim).filter(String::isNotEmpty).joinToString(" ")
    }

    fun buildQuery(sources: List<String>) = sources.joinToString("\n", transform = ::singleLine)

    fun cacheModel(targetCode: String) = "baidu-fanyi-v2-$targetCode"

    fun requireResultCount(expected: Int, actual: Int) {
        if (actual != expected) throw TranslationException("Baidu returned $actual results for $expected segments")
    }
}

/** One form request may translate independent OCR blocks. Its response must map back by position. */
@Singleton
class BaiduFanyiTranslator @Inject constructor(
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    override val prefersBatch = true

    override suspend fun translate(source: String, settings: Settings): String? =
        if (source.isBlank()) null else translateBatch(listOf(source), settings).single()

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> {
        if (sources.isEmpty()) return emptyList()
        if (settings.baiduFanyiAppId.isBlank() || settings.baiduFanyiSecretKey.isBlank()) {
            throw TranslationException("Baidu App ID / secret key is not configured")
        }
        val from = language(settings.sourceLang) ?: "auto"
        val to = language(settings.targetLang) ?: language(defaultTranslationTarget()) ?: "en"
        val model = BaiduFanyiBatchPolicy.cacheModel(to)
        val inputs = sources.map { it.trim() }
        val translations = LinkedHashMap<String, String?>()
        val keys = inputs.filter(String::isNotEmpty).distinct().associateWith { text ->
            cache.key(text, model, to, from)
        }
        val pieces = mutableListOf<Piece>()
        for ((text, key) in keys) {
            val hit = cache.get(key, settings)
            if (hit != null) {
                translations[text] = hit
            } else {
                val line = BaiduFanyiBatchPolicy.singleLine(text)
                for (chunk in splitProviderText(line, BaiduFanyiBatchPolicy.MAX_QUERY_BYTES)) {
                    val content = chunk.trim()
                    if (content.isEmpty()) {
                        pieces += Piece(text, "", chunk, "")
                    } else {
                        pieces += Piece(text, content, chunk.takeWhile(Char::isWhitespace), chunk.takeLastWhile(Char::isWhitespace))
                    }
                }
            }
        }

        // Pack as many lines as fit in q; the separator is a byte of the signed payload as well.
        if (pieces.isEmpty()) return inputs.map(translations::get)
        val network = pieces.filter { it.content.isNotEmpty() }
        val http = client.withApiTimeout(settings.apiTimeoutSeconds)
        var start = 0
        while (start < network.size) {
            currentCoroutineContext().ensureActive()
            var end = start
            var bytes = 0
            while (end < network.size) {
                val length = network[end].byteCount + if (end == start) 0 else 1
                if (bytes + length > BaiduFanyiBatchPolicy.MAX_QUERY_BYTES) break
                bytes += length
                end++
            }
            val batch = network.subList(start, end)
            val query = BaiduFanyiBatchPolicy.buildQuery(batch.map { it.content })
            val response = send(http, settings, from, to, query)
            BaiduFanyiBatchPolicy.requireResultCount(batch.size, response.size)
            batch.forEachIndexed { index, piece -> piece.translation = response[index] }
            start = end
        }

        currentCoroutineContext().ensureActive()
        for ((text, segments) in pieces.groupBy { it.source }) {
            val complete = segments.all { it.content.isEmpty() || it.translation != null }
            if (complete) {
                val translated = segments.joinToString("") { it.before + it.translation.orEmpty() + it.after }
                translations[text] = translated
                cache.put(keys.getValue(text), translated, settings)
            }
        }
        return inputs.map(translations::get)
    }

    private class Piece(val source: String, val content: String, val before: String, val after: String) {
        val byteCount = content.toByteArray(Charsets.UTF_8).size
        var translation: String? = null
    }

    private suspend fun send(
        http: OkHttpClient, settings: Settings, from: String, to: String, query: String,
    ): List<String?> {
        val salt = UUID.randomUUID().toString().replace("-", "")
        // Baidu hashes raw UTF-8 values before form percent-encoding.
        val digest = MessageDigest.getInstance("MD5")
        for (field in listOf(settings.baiduFanyiAppId, query, salt, settings.baiduFanyiSecretKey)) {
            val bytes = field.toByteArray(Charsets.UTF_8)
            try {
                digest.update(bytes)
            } finally {
                bytes.fill(0)
            }
        }
        val form = FormBody.Builder()
            .add("appid", settings.baiduFanyiAppId).add("salt", salt)
            .add("sign", digest.digest().lowercaseHex()).add("from", from).add("to", to).add("q", query)
            .build()
        val call = Request.Builder().url("https://fanyi-api.baidu.com/api/trans/vip/translate").post(form).build()
        return http.newCall(call).awaitTranslationPayload { raw ->
            val response = try {
                json.parseToJsonElement(raw) as? JsonObject
            } catch (invalid: kotlinx.serialization.SerializationException) {
                throw TranslationException("Baidu response could not be parsed", invalid)
            }
                ?: throw TranslationException("Invalid Baidu translation response")
            val code = (response["error_code"] as? JsonPrimitive)?.contentOrNull
            if (code != null && code != "52000") {
                val detail = (response["error_msg"] as? JsonPrimitive)?.contentOrNull.orEmpty()
                throw TranslationException("Baidu translation $code: $detail")
            }
            val results = response["trans_result"] as? JsonArray
                ?: throw TranslationException("Baidu response contains no translations")
            results.map { entry ->
                ((entry as? JsonObject)?.get("dst") as? JsonPrimitive)?.contentOrNull?.trim()
            }
        }
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }.flowOn(Dispatchers.IO)

    override suspend fun testConnection(settings: Settings): TestResult {
        if (settings.baiduFanyiAppId.isBlank() || settings.baiduFanyiSecretKey.isBlank()) {
            return TestResult(false, "Baidu App ID / secret key is missing")
        }
        return try {
            val to = language(settings.targetLang) ?: language(defaultTranslationTarget()) ?: "en"
            val probe = if (to == "en") "bonjour" else "hello"
            val output = send(client.withApiTimeout(settings.apiTimeoutSeconds), settings, "auto", to, probe).singleOrNull()
            if (output.isNullOrBlank()) TestResult(false, "Empty response") else TestResult(true, "OK sample: ${output.take(40)}")
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            TestResult(false, failure.message ?: "Baidu service unavailable")
        }
    }

    private fun language(tag: String): String? {
        val code = tag.trim().lowercase(Locale.ROOT)
        if (code.isEmpty() || code == "auto") return null
        if (code in setOf("zh-tw", "zh-hant", "zh-hk")) return "cht"
        val base = code.substringBefore('-')
        return languageAliases[base] ?: base
    }

    private companion object {
        val languageAliases = mapOf(
            "ja" to "jp", "ko" to "kor", "fr" to "fra", "es" to "spa", "ar" to "ara",
            "vi" to "vie", "bg" to "bul", "et" to "est", "da" to "dan", "fi" to "fin",
            "ro" to "rom", "sl" to "slo", "sv" to "swe",
        )
    }
}
