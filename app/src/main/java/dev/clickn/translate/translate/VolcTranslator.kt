package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.defaultTranslationTarget
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.util.sha256Hex
import dev.clickn.translate.util.signHmacChain
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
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
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

/** The request body and signed bytes must be identical, including their Content-Type. */
internal object VolcTranslateRequest {
    private const val host = "open.volcengineapi.com"
    private const val query = "Action=TranslateText&Version=2020-06-01"
    private const val signedHeaders = "content-type;host;x-content-sha256;x-date"
    private val utcFormat = DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss'Z'", Locale.ROOT).withZone(ZoneOffset.UTC)
    private val contentType = "application/json".toMediaType()

    fun create(body: JsonObject, settings: Settings, now: Instant = Instant.now()): Request {
        val bytes = body.toString().toByteArray(Charsets.UTF_8)
        val hash = sha256Hex(bytes)
        val timestamp = utcFormat.format(now)
        val scope = listOf(timestamp.take(8), settings.volcRegion.ifBlank { "cn-north-1" }, "translate", "request")
        val credential = scope.joinToString("/")
        val headers = "content-type:$contentType\nhost:$host\nx-content-sha256:$hash\nx-date:$timestamp\n"
        val canonical = "POST\n/\n$query\n$headers\n$signedHeaders\n$hash"
        val signingText = "HMAC-SHA256\n$timestamp\n$credential\n${sha256Hex(canonical.toByteArray(Charsets.UTF_8))}"
        val signature = signHmacChain(settings.volcSecretAccessKey.toByteArray(Charsets.UTF_8), scope, signingText)
        val auth = "HMAC-SHA256 Credential=${settings.volcAccessKeyId}/$credential, SignedHeaders=$signedHeaders, Signature=$signature"
        return Request.Builder().url("https://$host/?$query").post(bytes.toRequestBody(contentType))
            .header("Host", host).header("Content-Type", contentType.toString())
            .header("X-Date", timestamp).header("X-Content-Sha256", hash).header("Authorization", auth)
            .build()
    }
}

@Singleton
class VolcTranslator @Inject constructor(
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    override val prefersBatch = true

    override suspend fun translate(source: String, settings: Settings): String? =
        if (source.isBlank()) null else translateBatch(listOf(source), settings).single()

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> {
        if (sources.isEmpty()) return emptyList()
        requireCredentials(settings)
        val inputs = sources.map(String::trim)
        val from = language(settings.sourceLang)
        val to = language(settings.targetLang) ?: language(defaultTranslationTarget()) ?: "en"
        val keys = inputs.filter(String::isNotEmpty).distinct().associateWith {
            cache.key(it, "volc-$to", to, from.orEmpty())
        }
        val result = keys.mapValues { (_, key) -> cache.get(key, settings) }.toMutableMap()
        val pending = result.filterValues { it == null }.keys
        for (group in pending.chunked(16)) {
            currentCoroutineContext().ensureActive()
            val translated = request(settings, from, to, group)
            currentCoroutineContext().ensureActive()
            for ((index, source) in group.withIndex()) {
                val text = translated[index] ?: continue
                cache.put(keys.getValue(source), text, settings)
                result[source] = text
            }
        }
        return inputs.map(result::get)
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }.flowOn(Dispatchers.IO)

    override suspend fun testConnection(settings: Settings): TestResult = try {
        requireCredentials(settings)
        val target = language(settings.targetLang) ?: language(defaultTranslationTarget()) ?: "en"
        val probe = if (target == "en") "bonjour" else "hello"
        val sample = request(settings, null, target, listOf(probe)).single()
        if (sample.isNullOrBlank()) TestResult(false, "Empty response") else TestResult(true, "OK sample: ${sample.take(40)}")
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        TestResult(false, failure.message ?: "Volc service unavailable")
    }

    private suspend fun request(settings: Settings, from: String?, to: String, inputs: List<String>): List<String?> {
        val body = buildJsonObject {
            put("TargetLanguage", to)
            if (from != null) put("SourceLanguage", from)
            put("TextList", JsonArray(inputs.map(::JsonPrimitive)))
        }
        val call = client.withApiTimeout(settings.apiTimeoutSeconds).newCall(VolcTranslateRequest.create(body, settings))
        return call.awaitTranslationPayload(onHttpError = { status, text ->
            val document = runCatching { json.parseToJsonElement(text) as? JsonObject }.getOrNull()
            serviceError(document, "Volc HTTP $status") ?: TranslationException("Volc HTTP $status")
        }) { text ->
            val document = try {
                json.parseToJsonElement(text) as? JsonObject
            } catch (invalid: kotlinx.serialization.SerializationException) {
                throw TranslationException("Volc response could not be parsed", invalid)
            }
            serviceError(document, "Volc")?.let { throw it }
            val items = document?.get("TranslationList") as? JsonArray
                ?: throw TranslationException("Volc response contains no translations")
            if (items.size != inputs.size) {
                throw TranslationException("Volc returned ${items.size} results for ${inputs.size} segments")
            }
            items.map { item -> ((item as? JsonObject)?.get("Translation") as? JsonPrimitive)?.contentOrNull?.trim() }
        }
    }

    private fun serviceError(document: JsonObject?, prefix: String): TranslationException? {
        val metadata = document?.get("ResponseMetadata") as? JsonObject
        val problem = metadata?.get("Error") as? JsonObject ?: return null
        val code = (problem["Code"] as? JsonPrimitive)?.contentOrNull ?: "?"
        val message = (problem["Message"] as? JsonPrimitive)?.contentOrNull.orEmpty()
        return TranslationException("$prefix $code: $message")
    }

    private fun requireCredentials(settings: Settings) {
        if (settings.volcAccessKeyId.isBlank() || settings.volcSecretAccessKey.isBlank()) {
            throw TranslationException("Volc AccessKey / SecretKey is not configured")
        }
    }

    private fun language(code: String): String? = when (val tag = code.trim().lowercase(Locale.ROOT)) {
        "", "auto" -> null
        "zh-tw", "zh-hant", "zh-hk" -> "zh-Hant"
        else -> tag.substringBefore('-')
    }
}
