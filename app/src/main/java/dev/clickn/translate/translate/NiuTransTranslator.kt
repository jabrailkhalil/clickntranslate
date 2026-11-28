package dev.clickn.translate.translate

import dev.clickn.translate.data.NiuTransMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.withApiTimeout
import java.security.MessageDigest
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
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
import okhttp3.RequestBody
import okio.BufferedSink
import okhttp3.Response

internal object NiuTransAuthPolicy {
    fun authString(apiKey: String, parameters: Map<String, String>): String {
        val fields = parameters.filter { (name, value) -> name != "authStr" && value.isNotEmpty() }.toSortedMap()
        fields["apikey"] = apiKey
        val signed = fields.entries.joinToString("&") { it.key + "=" + it.value }
        return MessageDigest.getInstance("MD5").digest(signed.toByteArray(Charsets.UTF_8)).joinToString("") {
            (it.toInt() and 255).toString(16).padStart(2, '0')
        }
    }
}

internal object NiuTransBatchPolicy {
    const val MAX_ITEMS = 50
    const val MAX_CHARACTERS = 5000
    data class Entry(val index: Int, val text: String)
    data class Plan(val chunks: List<List<Entry>>, val rejectedIndexes: Set<Int>)

    fun accepts(text: String): Boolean = text.codePointCount(0, text.length) <= MAX_CHARACTERS

    fun plan(entries: List<Entry>): Plan {
        val groups = mutableListOf<List<Entry>>()
        val rejected = linkedSetOf<Int>()
        var current = mutableListOf<Entry>()
        var characters = 0
        for (entry in entries) {
            val length = entry.text.codePointCount(0, entry.text.length)
            if (length > MAX_CHARACTERS) {
                rejected.add(entry.index)
                continue
            }
            if (current.size == MAX_ITEMS || characters + length > MAX_CHARACTERS) {
                groups.add(current)
                current = mutableListOf()
                characters = 0
            }
            current.add(entry)
            characters += length
        }
        if (current.isNotEmpty()) groups.add(current)
        return Plan(groups, rejected)
    }
}

internal object NiuTransExecutionPolicy {
    fun prefersBatch(mode: NiuTransMode): Boolean = mode == NiuTransMode.FLASH
    fun canUseNativeBatch(mode: NiuTransMode, sourceLanguage: String): Boolean =
        prefersBatch(mode) && !sourceLanguage.equals("auto", ignoreCase = true)
}

private fun JsonObject.string(key: String): String? = (this[key] as? JsonPrimitive)?.contentOrNull
private fun niuFailure(code: String?, message: String?): TranslationException =
    TranslationException("NiuTrans " + (code ?: "error") + ": " + NiuTransDiagnosticPolicy.sanitize(message ?: "Unknown error"))

private fun JsonObject.checkStatus() {
    for ((codeName, detail) in listOf("errorCode" to "errorMsg", "resultCode" to "resultMsg")) {
        val code = string(codeName)
        if (code != null && code != "200") throw niuFailure(code, string(detail) ?: string("message"))
    }
}
private fun JsonObject.translation(): String = string("tgtText")?.trim()?.takeIf(String::isNotEmpty)
    ?: throw TranslationException("NiuTrans returned an empty translation")

internal object NiuTransBatchResponsePolicy {
    fun parse(body: JsonObject, expectedSources: List<String>): List<String?> {
        val items = body["tgtList"] as? JsonArray ?: throw TranslationException("NiuTrans batch response is missing tgtList")
        if (items.size != expectedSources.size) throw TranslationException(
            "NiuTrans batch result count mismatch: expected=" + expectedSources.size + ", actual=" + items.size)
        return items.mapIndexed { index, element ->
            val item = element as? JsonObject ?: throw TranslationException("Invalid NiuTrans batch result format: index=$index")
            val source = item.string("srcText")
            if (source != null && source != expectedSources[index]) throw TranslationException("NiuTrans batch result order mismatch: index=$index")
            val code = item.string("errorCode")
            if (code != null && code != "200") null else item.string("tgtText")?.trim()?.takeIf(String::isNotEmpty)
        }
    }
}

internal sealed interface NiuTransSseUpdate {
    data object Start : NiuTransSseUpdate
    data class Delta(val sequence: Long?, val text: String) : NiuTransSseUpdate
    data class Done(val result: String, val finishReason: String?) : NiuTransSseUpdate
    data class Error(val code: String?, val message: String) : NiuTransSseUpdate
}

private fun niuObject(raw: String, json: Json, kind: String): JsonObject {
    val result = try { json.parseToJsonElement(raw) as? JsonObject } catch (_: IllegalArgumentException) { null }
    return result ?: throw TranslationException("NiuTrans $kind could not be parsed: " + NiuTransDiagnosticPolicy.sanitize(raw))
}

private fun requireCompleteReason(reason: String?) {
    when (reason?.trim()?.lowercase(Locale.ROOT)) {
        "length", "max_tokens", "content_filter", "refusal", "error" -> throw TranslationException("NiuTrans translation incomplete ($reason)")
    }
}

internal object NiuTransSsePolicy {
    fun parse(data: String, json: Json): NiuTransSseUpdate {
        val event = niuObject(data, json, "stream response")
        return when (event.string("type")) {
            "start" -> NiuTransSseUpdate.Start
            "delta" -> NiuTransSseUpdate.Delta(event.string("seq")?.toLongOrNull(), event.string("delta").orEmpty())
            "done" -> NiuTransSseUpdate.Done(event.string("result").orEmpty(), event.string("finishReason"))
            "error" -> NiuTransSseUpdate.Error(event.string("errorCode"), event.string("message") ?: "Unknown error")
            else -> throw TranslationException("Unknown NiuTrans stream event: " + NiuTransDiagnosticPolicy.sanitize(data))
        }
    }
}

internal class NiuTransProRequestGate(
    private val cooldownAfterCompletionMs: Long = DEFAULT_COOLDOWN_AFTER_COMPLETION_MS,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000 },
    private val waitMs: suspend (Long) -> Unit = { delay(it) },
) {
    private val serial = Mutex()
    private var lastCompletion: Long? = null

    suspend fun <T> run(block: suspend () -> T): T = serial.withLock {
        lastCompletion?.let { last ->
            val wait = cooldownAfterCompletionMs - (nowMs() - last)
            if (wait > 0L) waitMs(wait)
        }
        try {
            block()
        } finally {
            lastCompletion = nowMs()
        }
    }

    companion object { const val DEFAULT_COOLDOWN_AFTER_COMPLETION_MS = 1000L }
}

internal object NiuTransProJsonResponsePolicy {
    fun parse(raw: String, json: Json): String {
        val obj = niuObject(raw, json, "response")
        if (obj.string("type") == "error") throw niuFailure(obj.string("errorCode"), obj.string("message") ?: obj.string("errorMsg"))
        obj.checkStatus()
        requireCompleteReason(obj.string("finishReason"))
        if (obj.string("type") == "done") return obj.string("result")?.trim()?.takeIf(String::isNotEmpty)
            ?: throw TranslationException("NiuTrans returned an empty translation")
        return obj.translation()
    }

    fun isJsonContentType(contentType: String?): Boolean {
        val media = contentType?.substringBefore(';')?.trim()?.lowercase(Locale.ROOT).orEmpty()
        return media == "application/json" || media.endsWith("+json")
    }
}

internal object NiuTransDiagnosticPolicy {
    private const val names = "apikey|api_key|authstr|authorization|token|access_token|secret"
    private val jsonField = Regex("""("(?i:$names)"\s*:\s*)"(?:\\.|[^"\\])*("|$)""")
    private val parameter = Regex("""(?i)(\b(?:$names)\s*=\s*)[^&\s]+""")

    fun sanitize(raw: String): String = parameter.replace(jsonField.replace(raw) { it.groupValues[1] + "\"***\"" }) {
        it.groupValues[1] + "***"
    }.replace('\r', ' ').replace('\n', ' ').take(500)
}

internal sealed interface NiuTransStreamEndResolution {
    data object Complete : NiuTransStreamEndResolution
    data class JsonFallback(val raw: String) : NiuTransStreamEndResolution
    data class Incomplete(val message: String) : NiuTransStreamEndResolution
}

internal object NiuTransStreamEndPolicy {
    fun resolve(completed: Boolean, eventCount: Int, deltaCount: Int, nonSseBody: String): NiuTransStreamEndResolution = when {
        completed -> NiuTransStreamEndResolution.Complete
        eventCount == 0 && nonSseBody.isNotBlank() -> NiuTransStreamEndResolution.JsonFallback(nonSseBody)
        else -> NiuTransStreamEndResolution.Incomplete("NiuTrans stream ended unexpectedly (events=$eventCount, deltas=$deltaCount)")
    }
}

@Singleton
class NiuTransTranslator @Inject constructor(
    private val client: OkHttpClient,
    private val json: Json,
    private val cache: TranslationCache,
) : Translator {
    private val pro = NiuTransProRequestGate()

    fun prefersBatch(settings: Settings): Boolean = NiuTransExecutionPolicy.prefersBatch(settings.niuTransMode)

    private data class Profile(
        val mode: NiuTransMode, val key: String, val app: String, val from: String, val to: String,
        val terms: String, val memory: String, val timeoutSeconds: Int,
    ) {
        val namespace = remoteTranslationModelFingerprint("NiuTrans-" + mode, ROOT, key, if (mode == NiuTransMode.FLASH) app else "")
        val context = JsonArray(listOf(from, terms, memory).map(::JsonPrimitive)).toString()
    }

    private fun profile(settings: Settings): Profile {
        val mode = settings.niuTransMode
        val key = settings.niuTransApiKey.trim()
        if (key.isEmpty()) throw TranslationException("NiuTrans API key is missing")
        val app = settings.niuTransAppId.trim()
        if (mode == NiuTransMode.FLASH && app.isEmpty()) throw TranslationException("NiuTrans Flash requires an App ID")
        fun unsupported(raw: String, role: String): Nothing {
            val tag = raw.trim().replace('_', '-')
            val label = Locale.forLanguageTag(tag).displayLanguage.ifBlank { tag }
            throw TranslationException("NiuTrans does not support the $role language: $label")
        }
        return Profile(mode, key, app, NiuTransLanguageCatalog.mapSource(settings.sourceLang, mode) ?: unsupported(settings.sourceLang, "source"),
            NiuTransLanguageCatalog.mapTarget(settings.targetLang, mode) ?: unsupported(settings.targetLang, "target"),
            settings.niuTransTermLibraryId.trim(), settings.niuTransMemoryLibraryId.trim(), settings.apiTimeoutSeconds)
    }

    private fun key(text: String, profile: Profile) = cache.key(text, profile.namespace, profile.to, profile.context)

    override suspend fun translate(source: String, settings: Settings): String? = withContext(Dispatchers.IO) {
        val text = source.trim()
        if (text.isEmpty()) return@withContext null
        checkSize(text)
        val profile = profile(settings)
        val key = key(text, profile)
        cache.get(key, settings)?.let { return@withContext it }
        val out = single(text, profile)
        currentCoroutineContext().ensureActive()
        cache.put(key, out, settings)
        out
    }

    private suspend fun single(text: String, profile: Profile): String {
        val request = request(profile, listOf(text))
        suspend fun execute(): String {
            val body = exchange(profile, request) { it.body?.string().orEmpty() }
            val parsed = niuObject(body, json, "response")
            parsed.checkStatus()
            requireCompleteReason(parsed.string("finishReason"))
            return parsed.translation()
        }
        return if (profile.mode == NiuTransMode.PRO) pro.run { execute() } else execute()
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        val text = source.trim()
        if (text.isEmpty()) return@flow
        if (settings.niuTransMode == NiuTransMode.FLASH) {
            translate(text, settings)?.let { emit(it) }
            return@flow
        }
        checkSize(text)
        val profile = profile(settings)
        val key = key(text, profile)
        cache.get(key, settings)?.let { emit(it); return@flow }
        val result = pro.run {
            exchange(profile, request(profile, listOf(text), stream = true)) { response ->
                readStream(response) { emit(it) }
            }
        }
        currentCoroutineContext().ensureActive()
        cache.put(key, result, settings)
    }.flowOn(Dispatchers.IO)

    private suspend fun readStream(response: Response, publish: suspend (String) -> Unit): String {
        val body = response.body ?: throw TranslationException("NiuTrans returned an empty translation")
        if (NiuTransProJsonResponsePolicy.isJsonContentType(body.contentType()?.toString())) {
            return NiuTransProJsonResponsePolicy.parse(body.string(), json).also { publish(it) }
        }
        val lines = body.source()
        val sequences = hashSetOf<Long>()
        val interim = StringBuilder()
        val other = StringBuilder()
        var events = 0
        var deltas = 0
        while (true) {
            currentCoroutineContext().ensureActive()
            val line = lines.readUtf8Line() ?: break
            if (!line.startsWith("data:")) {
                if (events == 0 && line.isNotBlank() && !line.startsWith(':') && !line.startsWith("event:")) other.appendLine(line)
                continue
            }
            val data = line.substring(5).trim()
            if (data.isEmpty()) continue
            events++
            when (val event = NiuTransSsePolicy.parse(data, json)) {
                NiuTransSseUpdate.Start -> Unit
                is NiuTransSseUpdate.Error -> throw niuFailure(event.code, event.message)
                is NiuTransSseUpdate.Delta -> {
                    if ((event.sequence == null || sequences.add(event.sequence)) && event.text.isNotEmpty()) {
                        deltas++
                        interim.append(event.text)
                        publish(interim.toString())
                    }
                }
                is NiuTransSseUpdate.Done -> {
                    requireCompleteReason(event.finishReason)
                    val result = event.result.trim().ifEmpty { interim.toString().trim() }
                    if (result.isEmpty()) throw TranslationException("NiuTrans returned an empty translation")
                    if (result != interim.toString()) publish(result)
                    return result
                }
            }
        }
        return when (val end = NiuTransStreamEndPolicy.resolve(false, events, deltas, other.toString())) {
            is NiuTransStreamEndResolution.JsonFallback -> NiuTransProJsonResponsePolicy.parse(end.raw, json).also { publish(it) }
            is NiuTransStreamEndResolution.Incomplete -> throw TranslationException(end.message)
            NiuTransStreamEndResolution.Complete -> interim.toString()
        }
    }

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> =
        translateBatchIncremental(sources, settings) {}

    override suspend fun translateBatchIncremental(
        sources: List<String>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val owner = currentCoroutineContext()
        val values = MutableList<String?>(sources.size) { null }
        val pending = mutableListOf<NiuTransBatchPolicy.Entry>()
        val active = sources.mapIndexedNotNull { index, source ->
            source.trim().takeIf(String::isNotEmpty)?.let { NiuTransBatchPolicy.Entry(index, it) }
        }
        if (active.isEmpty()) return values
        val profile = profile(settings)
        fun publish(index: Int, text: String?, elapsedMs: Long = 0) {
            owner.ensureActive()
            values[index] = text
            onUpdate(BatchTranslationUpdate(index, text, elapsedMs))
        }
        for (entry in active) {
            val found = cache.get(key(entry.text, profile), settings)
            if (found == null) pending += entry else publish(entry.index, found)
        }
        val plan = NiuTransBatchPolicy.plan(pending)
        for (index in plan.rejectedIndexes) publish(index, null)
        for (chunk in plan.chunks) {
            owner.ensureActive()
            if (NiuTransExecutionPolicy.canUseNativeBatch(profile.mode, profile.from)) {
                val started = System.nanoTime()
                val texts = chunk.map { it.text }
                val translated = withContext(Dispatchers.IO) {
                    val raw = exchange(profile, request(profile, texts, array = true)) { it.body?.string().orEmpty() }
                    val body = niuObject(raw, json, "batch response")
                    body.checkStatus()
                    NiuTransBatchResponsePolicy.parse(body, texts)
                }
                val elapsed = (System.nanoTime() - started) / 1_000_000L
                for ((index, entry) in chunk.withIndex()) {
                    owner.ensureActive()
                    val value = translated[index]
                    if (value != null) cache.put(key(entry.text, profile), value, settings)
                    publish(entry.index, value, elapsed)
                }
            } else for (entry in chunk) {
                val started = System.nanoTime()
                val value = try {
                    translate(entry.text, settings)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    null
                }
                publish(entry.index, value, (System.nanoTime() - started) / 1_000_000L)
            }
        }
        return values
    }

    override suspend fun testConnection(settings: Settings): TestResult = withContext(Dispatchers.IO) {
        val started = System.nanoTime()
        try {
            single("hello", profile(settings.copy(sourceLang = "en", targetLang = "zh")))
            TestResult(true, "OK " + (System.nanoTime() - started) / 1_000_000 + "ms")
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            TestResult(false, failure.message.orEmpty())
        }
    }

    private fun checkSize(text: String) {
        if (!NiuTransBatchPolicy.accepts(text)) throw TranslationException("NiuTrans request exceeds 5000 characters")
    }

    private fun request(p: Profile, texts: List<String>, array: Boolean = false, stream: Boolean = false): Request {
        val isFlash = p.mode == NiuTransMode.FLASH
        val path = if (!isFlash) "/llm" else if (array) "/array" else ""
        val payload = buildJsonObject {
            if (isFlash) {
                val fields = linkedMapOf("appId" to p.app, "from" to p.from)
                if (!array) fields["srcText"] = texts.single()
                fields["timestamp"] = System.currentTimeMillis().toString()
                fields["to"] = p.to
                if (p.terms.isNotEmpty()) fields["termLibraryId"] = p.terms
                if (p.memory.isNotEmpty()) fields["memoryLibraryId"] = p.memory
                fields.forEach { (name, value) -> put(name, value) }
                if (array) put("srcText", JsonArray(texts.map(::JsonPrimitive)))
                put("authStr", NiuTransAuthPolicy.authString(p.key, fields))
            } else {
                put("from", p.from)
                put("to", p.to)
                put("apikey", p.key)
                put("srcText", texts.single())
                put("stream", stream)
                if (p.terms.isNotEmpty()) put("termLibraryId", p.terms)
                if (p.memory.isNotEmpty()) put("memoryLibraryId", p.memory)
            }
        }
        val bytes = payload.toString().toByteArray(Charsets.UTF_8)
        // A translation POST consumes provider quota and has no idempotency key.
        val body = object : RequestBody() {
            override fun contentType() = JSON_CONTENT_TYPE
            override fun contentLength() = bytes.size.toLong()
            override fun isOneShot() = true
            override fun writeTo(sink: BufferedSink) { sink.write(bytes) }
        }
        return Request.Builder().url(ROOT + path)
            .header("Accept", if (stream) "text/event-stream" else "application/json")
            .post(body)
            .build()
    }

    private suspend inline fun <T> exchange(profile: Profile, request: Request, read: (Response) -> T): T =
        client.withApiTimeout(profile.timeoutSeconds).newCall(request).executeForTranslation().use { response ->
            if (!response.isSuccessful) throw TranslationException("NiuTrans HTTP " + response.code + ": " +
                NiuTransDiagnosticPolicy.sanitize(response.peekBody(2048).string()))
            read(response)
        }

    private companion object {
        val JSON_CONTENT_TYPE = "application/json; charset=utf-8".toMediaType()
        const val ROOT = "https://api.niutrans.com/v2/text/translate"
    }
}
