package dev.clickn.translate.translate

import android.content.Context
import dev.clickn.translate.data.AppLocalePrefs
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.DeeplProtocol
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.withApiTimeout
import java.text.NumberFormat
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import kotlinx.serialization.json.put
import okhttp3.FormBody
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody

private const val MAX_TRANSLATE_BODY = 128 * 1024L
private val jsonMediaType = "application/json; charset=utf-8".toMediaType()
private val sourceLanguages = "BG CS DA DE EL EN ES ET FI FR HU ID IT JA KO LT LV NL PL PT RO RU SK SL SV TR UK ZH".split(' ').toSet()

private data class DeepLLanguages(val source: String?, val target: String) {
    constructor(settings: Settings) : this(
        settings.sourceLang.substringBefore('-').uppercase().takeIf { it in sourceLanguages },
        when (val target = settings.targetLang.trim().uppercase()) {
            "ZH-CN" -> "ZH"
            "ZH-TW" -> "ZH-HANT"
            "EN" -> "EN-US"
            else -> target
        },
    )
}

private class DeepLHttpError(val status: Int, val detail: String, url: HttpUrl) :
    Exception("DeepL HTTP $status ($url): $detail")

@Singleton
class DeepLTranslator @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    private val localizedStrings by lazy { AppLocalePrefs.live(appContext, updateDefault = false) }
    override val prefersBatch: Boolean get() = true

    private fun cacheScope(pair: DeepLLanguages, settings: Settings): String {
        val mode = settings.deeplProtocol
        val route = buildList {
            add(mode.name)
            if (mode != DeeplProtocol.DEEPLX) {
                add(settings.deeplPro.toString())
                add(settings.deeplApiKey)
            }
            if (mode != DeeplProtocol.OFFICIAL) {
                add(settings.deeplBaseUrl.trim())
                add(settings.deeplBearerAuth.toString())
                add(settings.deeplCustomToken)
            }
        }
        // TranslationCache returns a fingerprint. A credential is never kept in a cache entry.
        return cache.key(pair.source.orEmpty(), "deepl", pair.target, route.joinToString("\u0000"))
    }

    override suspend fun translate(source: String, settings: Settings): String? {
        val text = source.trim()
        if (text.isEmpty()) return null
        val pair = DeepLLanguages(settings)
        val key = cache.key(text, "deepl", pair.target, cacheScope(pair, settings))
        cache.get(key, settings)?.let { return it }
        val translated = try {
            when (settings.deeplProtocol) {
                DeeplProtocol.OFFICIAL -> officialOne(text, pair, settings)
                DeeplProtocol.DEEPLX -> proxyTranslation(text, pair, settings)
                DeeplProtocol.AUTO -> {
                    requireProxy(settings)
                    requireOfficial(settings)
                    try {
                        proxyTranslation(text, pair, settings)
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (proxyError: Exception) {
                        try {
                            officialOne(text, pair, settings)
                        } catch (cancelled: CancellationException) {
                            throw cancelled
                        } catch (officialError: Exception) {
                            throw TranslationException("Both AUTO endpoints failed: deeplx=" + proxyError.message +
                                "; official=" + officialError.message, officialError)
                        }
                    }
                }
            }
        } catch (failure: DeepLHttpError) {
            throw TranslationException(failure.message.orEmpty(), failure)
        }
        cache.put(key, translated, settings)
        return translated
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> {
        if (settings.deeplProtocol != DeeplProtocol.OFFICIAL) {
            return sources.map { source ->
                try {
                    translate(source, settings)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    null
                }
            }
        }

        val pair = DeepLLanguages(settings)
        val scope = cacheScope(pair, settings)
        val output = arrayOfNulls<String>(sources.size)
        val waiting = mutableListOf<IndexedValue<String>>()
        sources.forEachIndexed { index, raw ->
            val text = raw.trim()
            if (text.isNotEmpty()) {
                val hit = cache.get(cache.key(text, "deepl", pair.target, scope), settings)
                if (hit == null) waiting += IndexedValue(index, text) else output[index] = hit
            }
        }
        if (waiting.isEmpty()) return output.asList()
        val authorization = requireOfficial(settings)
        val languageBytes = appendLanguages(FormBody.Builder(), pair).build().contentLength()
        val fieldBudget = MAX_TRANSLATE_BODY - languageBytes
        var used = languageBytes
        val batch = mutableListOf<IndexedValue<String>>()

        suspend fun flush() {
            if (batch.isEmpty()) return
            val response = officialTranslation(batch.map { it.value }, pair, settings, authorization)
            for ((position, entry) in batch.withIndex()) {
                val translated = response.getOrNull(position) ?: continue
                output[entry.index] = translated
                cache.put(cache.key(entry.value, "deepl", pair.target, scope), translated, settings)
            }
            batch.clear()
            used = languageBytes
        }

        try {
            for (entry in waiting) {
                // Include the '&' separating each encoded text field from the language fields.
                val bytes = encodedTextBytes(entry.value)
                if (bytes > MAX_TRANSLATE_BODY - used) flush()
                if (bytes > fieldBudget) {
                    val value = translateOversize(entry.value, pair, settings, authorization, fieldBudget) ?: continue
                    output[entry.index] = value
                    cache.put(cache.key(entry.value, "deepl", pair.target, scope), value, settings)
                } else {
                    batch += entry
                    used += bytes
                }
            }
            flush()
        } catch (failure: DeepLHttpError) {
            throw TranslationException(failure.message.orEmpty(), failure)
        }
        return output.asList()
    }

    private fun requireOfficial(settings: Settings): String {
        if (settings.deeplApiKey.isBlank()) throw TranslationException(localizedStrings.getString(R.string.err_deepl_no_api_key))
        return "DeepL-Auth-Key " + settings.deeplApiKey
    }

    private fun requireProxy(settings: Settings) {
        if (settings.deeplBaseUrl.isBlank()) throw TranslationException("Configure a Base URL in settings for deeplx")
    }

    private fun officialUrl(settings: Settings, method: String): HttpUrl {
        val host = if (settings.deeplPro) "api.deepl.com" else "api-free.deepl.com"
        return "https://$host/v2/$method".toHttpUrl()
    }

    private fun proxyUrl(settings: Settings): HttpUrl {
        requireProxy(settings)
        val base = settings.deeplBaseUrl.trim().toHttpUrl()
        val path = base.encodedPath.trimEnd('/')
        val finalPath = if (path.endsWith("/translate")) path else "$path/translate"
        return base.newBuilder().encodedPath(finalPath).build()
    }

    private fun appendLanguages(form: FormBody.Builder, pair: DeepLLanguages): FormBody.Builder {
        form.add("target_lang", pair.target)
        pair.source?.let { form.add("source_lang", it) }
        return form
    }

    private suspend fun officialTranslation(
        texts: List<String>,
        pair: DeepLLanguages,
        settings: Settings,
        authorization: String,
    ): List<String?> {
        val fields = FormBody.Builder()
        texts.forEach { fields.add("text", it) }
        return exchange(officialUrl(settings, "translate"), appendLanguages(fields, pair).build(), authorization, settings) { reply ->
            reply["translations"]?.jsonArray.orEmpty().map { it.jsonObject["text"]?.jsonPrimitive?.contentOrNull?.trim() }
        }
    }

    private fun encodedTextBytes(text: String): Long =
        FormBody.Builder().add("text", text).build().contentLength() + 1L

    private suspend fun officialOne(text: String, pair: DeepLLanguages, settings: Settings): String {
        val authorization = requireOfficial(settings)
        val fieldBudget = MAX_TRANSLATE_BODY - appendLanguages(FormBody.Builder(), pair).build().contentLength()
        val value = if (encodedTextBytes(text) <= fieldBudget) {
            officialTranslation(listOf(text), pair, settings, authorization).firstOrNull()
        } else {
            translateOversize(text, pair, settings, authorization, fieldBudget)
        }
        return value ?: throw TranslationException(localizedStrings.getString(R.string.err_deepl_no_translation))
    }

    private suspend fun translateOversize(
        text: String,
        pair: DeepLLanguages,
        settings: Settings,
        authorization: String,
        fieldBudget: Long,
    ): String? {
        val translated = StringBuilder()
        var start = 0
        while (start < text.length) {
            var low = start
            var high = start + minOf(text.length - start, MAX_TRANSLATE_BODY.toInt())
            while (low < high) {
                val middle = low + (high - low + 1) / 2
                if (encodedTextBytes(text.substring(start, middle)) <= fieldBudget) low = middle else high = middle - 1
            }
            var end = low
            if (end in start + 1 until text.length) {
                if (text[end - 1].isHighSurrogate() && text[end].isLowSurrogate()) end--
                val candidates = end downTo start + maxOf(1, (end - start) / 2)
                end = candidates.firstOrNull { text[it - 1] in ".!?。！？\n" }
                    ?: candidates.firstOrNull { text[it - 1].isWhitespace() }
                    ?: end
            }
            if (end == start) throw TranslationException("DeepL language fields leave too little room for text in the request")
            val part = text.substring(start, end)
            val trimmed = part.trim()
            if (trimmed.isEmpty()) {
                translated.append(part)
            } else {
                val value = officialTranslation(listOf(trimmed), pair, settings, authorization).firstOrNull() ?: return null
                translated.append(part.takeWhile(Char::isWhitespace)).append(value).append(part.takeLastWhile(Char::isWhitespace))
            }
            start = end
        }
        return translated.toString()
    }

    private suspend fun proxyTranslation(text: String, pair: DeepLLanguages, settings: Settings): String {
        val url = proxyUrl(settings)
        val token = settings.deeplCustomToken
        val auth = token.takeIf { it.isNotBlank() }?.let {
            (if (settings.deeplBearerAuth) "Bearer " else "DeepL-Auth-Key ") + it
        }
        val body = buildJsonObject {
            put("text", text)
            put("source_lang", pair.source ?: "auto")
            put("target_lang", pair.target)
        }.toString().toRequestBody(jsonMediaType)
        return exchange(url, body, auth, settings) { reply ->
            val code = reply["code"]?.jsonPrimitive?.int ?: 200
            val translated = reply["data"]?.jsonPrimitive?.contentOrNull
            if (code != 200) {
                val reason = reply["message"]?.jsonPrimitive?.contentOrNull ?: translated ?: reply.toString()
                throw TranslationException("DeepLX code $code: $reason")
            }
            translated?.trim() ?: throw TranslationException(localizedStrings.getString(R.string.err_deepl_no_translation))
        }
    }

    private suspend fun <T> exchange(
        url: HttpUrl,
        body: RequestBody?,
        authorization: String?,
        settings: Settings,
        decode: (JsonObject) -> T,
    ): T {
        val request = Request.Builder().url(url).header("Accept", "application/json")
        authorization?.let { request.header("Authorization", it) }
        if (body != null) request.post(body)
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request.build()).awaitTranslationPayload(
            onHttpError = { code, raw ->
                val message = runCatching { json.parseToJsonElement(raw).jsonObject["message"]?.jsonPrimitive?.contentOrNull }.getOrNull()
                DeepLHttpError(code, message ?: raw.take(200), url)
            },
        ) { raw ->
            try {
                decode(json.parseToJsonElement(raw).jsonObject)
            } catch (failure: TranslationException) {
                throw failure
            } catch (failure: IllegalArgumentException) {
                throw TranslationException(localizedStrings.getString(R.string.err_deepl_parse_failed_format, raw.take(200)), failure)
            }
        }
    }

    override suspend fun testConnection(settings: Settings): TestResult {
        suspend fun check(official: Boolean): TestResult = try {
            val message = if (official) {
                val auth = requireOfficial(settings)
                exchange(officialUrl(settings, "usage"), null, auth, settings) { reply ->
                    val used = reply["character_count"]?.jsonPrimitive?.long ?: 0
                    val limit = reply["character_limit"]?.jsonPrimitive?.long ?: 0
                    val percent = if (limit > 0) ((limit - used).toDouble() * 100 / limit).toInt() else 0
                    val format = NumberFormat.getIntegerInstance(localizedStrings.resources.configuration.locales[0])
                    localizedStrings.getString(R.string.settings_test_ok_deepl_format, format.format(used), format.format(limit), percent)
                }
            } else {
                val sample = proxyTranslation("Hello", DeepLLanguages(settings), settings)
                localizedStrings.getString(R.string.settings_test_ok_deepl_custom_format, sample.take(100))
            }
            TestResult(true, message)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: DeepLHttpError) {
            val suffix = if (official && failure.status == 403) {
                " (" + localizedStrings.getString(R.string.settings_test_deepl_403_hint) + ")"
            } else ""
            TestResult(false, "HTTP " + failure.status + ": " + failure.detail + suffix)
        } catch (failure: Exception) {
            TestResult(false, failure.message ?: failure.javaClass.simpleName)
        }
        return when (settings.deeplProtocol) {
            DeeplProtocol.OFFICIAL -> check(official = true)
            DeeplProtocol.DEEPLX -> if (settings.deeplBaseUrl.isBlank()) {
                TestResult(false, "Configure a Base URL for deeplx")
            } else check(official = false)
            DeeplProtocol.AUTO -> {
                if (settings.deeplBaseUrl.isBlank() || settings.deeplApiKey.isBlank()) {
                    TestResult(false, "AUTO mode requires both a deeplx Base URL and a DeepL API key")
                } else {
                    val proxy = check(official = false)
                    val service = check(official = true)
                    TestResult(proxy.success || service.success, "[deeplx] " + proxy.message + " [official] " + service.message)
                }
            }
        }
    }
}
