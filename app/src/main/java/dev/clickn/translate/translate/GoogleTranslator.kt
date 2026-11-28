package dev.clickn.translate.translate

import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.defaultTranslationTarget
import dev.clickn.translate.data.withApiTimeout
import java.util.Locale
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
import kotlinx.serialization.json.JsonPrimitive
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request

@Singleton
class GoogleTranslator @Inject constructor(
    @ApplicationContext @Suppress("UNUSED_PARAMETER") appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    override suspend fun translate(source: String, settings: Settings): String? {
        val input = source.trim()
        if (input.isEmpty()) return null

        val from = language(settings.sourceLang)
        val to = target(settings)
        val key = cache.key(input, "google", to, from)
        cache.get(key, settings)?.let { return it }
        val http = client.withApiTimeout(settings.apiTimeoutSeconds)
        val result = StringBuilder()
        for (part in splitProviderText(input, 1800)) {
            currentCoroutineContext().ensureActive()
            val first = part.indexOfFirst { !it.isWhitespace() }
            if (first < 0) {
                result.append(part)
                continue
            }
            val end = part.indexOfLast { !it.isWhitespace() } + 1
            result.append(part, 0, first)
            result.append(fetch(http, part.substring(first, end), from, to))
            result.append(part, end, part.length)
        }
        currentCoroutineContext().ensureActive()
        return result.toString().also { cache.put(key, it, settings) }
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }.flowOn(Dispatchers.IO)

    override suspend fun testConnection(settings: Settings): TestResult = try {
        val value = fetch(client.withApiTimeout(settings.apiTimeoutSeconds), "hello", "en", target(settings))
        TestResult(true, "OK hello→$value")
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        TestResult(false, failure.message ?: "Google service unavailable")
    }

    private suspend fun fetch(http: OkHttpClient, text: String, from: String, to: String): String {
        val url = endpoint.newBuilder().addQueryParameter("sl", from).addQueryParameter("tl", to)
            .addQueryParameter("q", text).build()
        val request = Request.Builder().url(url).header("User-Agent", "Mozilla/5.0 (Android) ClickTranslate").build()
        return http.newCall(request).awaitTranslationPayload { response ->
            val data = try {
                json.parseToJsonElement(response) as? JsonArray
            } catch (invalid: kotlinx.serialization.SerializationException) {
                throw TranslationException("Google response could not be parsed", invalid)
            }
            val sentences = data?.firstOrNull() as? JsonArray
                ?: throw TranslationException("Google response contains no translation segments")
            buildString {
                for (entry in sentences) {
                    val value = (entry as? JsonArray)?.firstOrNull() as? JsonPrimitive
                    if (value != null && value.isString) append(value.content)
                }
            }.ifEmpty { throw TranslationException("Google returned an empty translation") }
        }
    }

    private fun target(settings: Settings): String =
        language(settings.targetLang).takeUnless { it == "auto" } ?: language(defaultTranslationTarget())

    private fun language(code: String): String = when (val tag = code.trim().lowercase(Locale.ROOT)) {
        "" -> "auto"
        "zh", "zh-cn", "zh-hans" -> "zh-CN"
        "zh-tw", "zh-hant" -> "zh-TW"
        else -> tag.substringBefore('-')
    }

    private companion object {
        val endpoint = "https://translate.googleapis.com/translate_a/single?client=gtx&dt=t".toHttpUrl()
    }
}
