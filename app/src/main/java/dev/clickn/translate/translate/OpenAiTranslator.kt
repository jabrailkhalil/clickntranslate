package dev.clickn.translate.translate

import android.content.Context
import dev.clickn.translate.data.AppLocalePrefs
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response

@Singleton
class OpenAiTranslator @Inject constructor(
    @ApplicationContext private val appContext: Context, private val client: OkHttpClient,
    private val json: Json, cache: TranslationCache, private val performanceDiagnostics: RuntimePerformanceDiagnostics,
) : Translator {
    private val localizedStrings by lazy { AppLocalePrefs.live(appContext, updateDefault = false) }
    private val session = RemoteLlmSession(RemoteLlmFamily.OPENAI, json, cache, { Languages.nameOf(appContext, it) },
        { if (it.apiKey.isBlank()) throw TranslationException(localizedStrings.getString(R.string.err_openai_no_api_key)) }, ::exchange)

    override val supportsStructuredContextBatch = true
    override fun handlesTranslationFailureRetry(settings: Settings) = session.shared(settings)
    override fun batchPromptScope(settings: Settings) = if (session.shared(settings)) BatchPromptScope.SHARED_PAGE else BatchPromptScope.ISOLATED_ITEMS
    override suspend fun translate(source: String, settings: Settings) = session.translate(source, settings)
    override fun translateStream(source: String, settings: Settings) = session.stream(source, settings)
    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> =
        if (session.shared(settings)) session.page(sources, settings) {} else super.translateBatch(sources, settings)
    override suspend fun translateBatchIncremental(sources: List<String>, settings: Settings, onUpdate: (BatchTranslationUpdate) -> Unit) =
        if (session.shared(settings)) session.page(sources, settings, onUpdate) else super.translateBatchIncremental(sources, settings, onUpdate)

    private fun route(settings: Settings, path: String, stream: Boolean): Request.Builder {
        val base = settings.baseUrl.trim().toHttpUrl()
        val url = base.newBuilder().encodedPath(base.encodedPath.trimEnd('/') + "/" + path).build()
        return Request.Builder().url(url).header("Authorization", "Bearer ${settings.apiKey}")
            .header("Accept", if (stream) "text/event-stream" else "application/json")
    }

    private fun chat(settings: Settings, body: ChatRequest, thinking: OpenAiThinkingControl?): Request {
        val content = json.encodeToString(ChatRequest.serializer(), body)
        val payload = thinking?.let { RemoteThinkingPolicy.mergeIntoPayload(content, it, json) } ?: content
        return route(settings, "chat/completions", body.stream).header("Content-Type", "application/json")
            .post(payload.toRequestBody("application/json".toMediaType())).build()
    }

    private suspend fun <T> call(settings: Settings, timeout: Int, trace: RemoteExchange, wantsFormat: Boolean,
                                 request: (ChatResponseFormat?) -> Request, receive: suspend (Response) -> T): T {
        val store = RemoteJsonResponseFormatCapability.tracker
        val key = if (wantsFormat) RemoteJsonResponseFormatCapability.openAiKey(settings) else null
        var formatted = key != null && store.shouldSend(key)
        val http = client.withApiTimeout(timeout)
        while (true) {
            val wire = request(jsonObjectResponseFormatOrNull(formatted))
            trace.outbound(wire)
            http.newCall(wire).executeForTranslation().use { response ->
                if (response.isSuccessful) {
                    if (formatted) store.recordSupported(requireNotNull(key))
                    return receive(response)
                }
                val raw = response.body?.string().orEmpty()
                if (formatted && JsonResponseFormatRejectionPolicy.isExplicitRejection(response.code, raw)) {
                    store.recordUnsupported(requireNotNull(key))
                    formatted = false
                } else {
                    val message = "HTTP ${response.code}: ${raw.take(200)}"
                    if (trace.action == RemoteLlmAction.PAGE && settings.runtimeTranslationVisualContext != null &&
                        VisualRequestFallbackPolicy.shouldRetryWithoutImage(response.code)) throw VisualContextRejectedException(message)
                    throw TranslationException(message)
                }
            }
        }
    }

    private suspend fun exchange(settings: Settings, prompt: ResolvedOpenAiRequest, stream: Boolean, trace: RemoteExchange,
                                 emit: (suspend (String) -> Unit)?): String {
        val thinking = RemoteThinkingPolicy.openAi(settings.baseUrl, settings.model, settings.openAiRequestOptions)
        val turns = buildOpenAiChatMessages(prompt, settings.runtimeTranslationVisualContext, settings.openAiRequestOptions.imageDetailWireValue())
        return call(settings, prompt.timeoutSeconds, trace, trace.action == RemoteLlmAction.PAGE, { format ->
            chat(settings, ChatRequest(settings.model, turns, temperature = prompt.temperature, topP = prompt.topP,
                stream = stream, maxTokens = prompt.maxTokens, responseFormat = format), thinking)
        }) { response ->
            if (stream) readStream(response, trace, emit) else {
                val result = decode(response.body?.string().orEmpty())
                metrics(trace, result.usage, null)
                result.choices.firstOrNull()?.message?.content?.trim() ?: noText()
            }
        }
    }

    private fun noText(): Nothing = throw TranslationException(localizedStrings.getString(R.string.err_openai_no_choices))
    private fun decode(body: String): ChatResponse = try { json.decodeFromString(ChatResponse.serializer(), body) }
        catch (e: IllegalArgumentException) { throw TranslationException(localizedStrings.getString(R.string.err_openai_parse_failed_format, body.take(200)), e) }

    private suspend fun readStream(response: Response, trace: RemoteExchange, emit: (suspend (String) -> Unit)?): String {
        val input = response.body?.source() ?: throw TranslationException("empty response body")
        val text = StringBuilder()
        var first: Long? = null
        var usage: ChatUsage? = null
        while (true) {
            val line = input.readUtf8Line() ?: break
            if (!line.startsWith("data:")) continue
            val data = line.substring(5).trim()
            if (data == "[DONE]") break
            val decoded = try { json.decodeFromString(ChatStreamChunk.serializer(), data) }
                catch (_: IllegalArgumentException) { trace.malformed(data); continue }
            decoded.checkTextCompletion()
            if (decoded.usage != null) usage = decoded.usage
            val delta = decoded.choices.firstOrNull()?.delta?.content ?: continue
            if (delta.isNotEmpty() && first == null) first = trace.elapsedMs()
            text.append(delta)
            if (emit != null) emit(text.toString())
        }
        if (text.isNotEmpty()) metrics(trace, usage, first)
        val value = text.toString()
        return if (trace.action == RemoteLlmAction.PAGE) value.trim().takeIf(String::isNotEmpty) ?: noText() else value
    }

    private fun metrics(trace: RemoteExchange, usage: ChatUsage?, first: Long?) = performanceDiagnostics.recordLlmInference(
        totalMs = trace.elapsedMs(), firstTokenMs = first, inputTokens = usage?.promptTokens, outputTokens = usage?.completionTokens)

    override suspend fun testConnection(settings: Settings): TestResult = withContext(Dispatchers.IO) {
        if (settings.apiKey.isBlank()) return@withContext TestResult(false, localizedStrings.getString(R.string.err_openai_no_api_key))
        val http = client.withApiTimeout(OpenAiRequestPolicy.remoteLlmTimeoutSeconds(settings.apiTimeoutSeconds))
        val models = remoteOptional {
            http.newCall(route(settings, "models", false).get().build()).executeForTranslation().use {
                if (!it.isSuccessful) emptyList() else json.decodeFromString(ModelsResponse.serializer(), it.body?.string().orEmpty())
                    .data.mapNotNull(ModelInfo::id).toSortedSet().toList()
            }
        }.orEmpty()
        if (models.isNotEmpty()) return@withContext TestResult(true, localizedStrings.getString(R.string.settings_test_ok_openai_models_format, models.size), models)
        try {
            val start = System.nanoTime()
            val request = chat(settings, ChatRequest(settings.model, listOf(OpenAiRequestMessage("user", JsonPrimitive("ping"))),
                temperature = 0.0, maxTokens = 1), null)
            http.newCall(request).executeForTranslation().use {
                if (it.isSuccessful) TestResult(true, localizedStrings.getString(R.string.settings_test_ok_openai_chat_format,
                    settings.model, ((System.nanoTime() - start) / 1_000_000).toInt()))
                else TestResult(false, "HTTP ${it.code}: ${it.body?.string().orEmpty().take(200)}")
            }
        } catch (cancel: CancellationException) { throw cancel }
        catch (e: Exception) { TestResult(false, e.message ?: e.javaClass.simpleName) }
    }

    override suspend fun translateWord(source: String, settings: Settings) = lookup(source, settings, false)
    override suspend fun translateWordCompact(source: String, settings: Settings) = lookup(source, settings, true)

    private suspend fun lookup(source: String, settings: Settings, compact: Boolean): WordResult? {
        val word = source.trim()
        if (word.isEmpty() || settings.apiKey.isBlank()) return null
        val sourceDisplay = Languages.nameOf(appContext, settings.sourceLang)
        val targetDisplay = Languages.nameOf(appContext, settings.targetLang)
        val prompt = if (compact) compactDictionaryPrompt(sourceDisplay, targetDisplay) else
            fullDictionaryPrompt(sourceDisplay, targetDisplay) + settings.runtimeTranslationContext
        val messages = listOf(OpenAiRequestMessage("system", JsonPrimitive(prompt)),
            OpenAiRequestMessage("user", buildOpenAiUserContent(word, visualContext = session.visualContext(settings),
                imageDetail = settings.openAiRequestOptions.imageDetailWireValue())))
        val thinking = RemoteThinkingPolicy.openAi(settings.baseUrl, settings.model, settings.openAiRequestOptions)
        val action = if (compact) RemoteLlmAction.COMPACT_DICTIONARY else RemoteLlmAction.DICTIONARY
        val trace = RemoteExchange(RemoteLlmFamily.OPENAI, action, false)
        return withContext(Dispatchers.IO) {
            remoteOptional {
                call(settings, settings.apiTimeoutSeconds, trace, true, { format -> chat(settings,
                    ChatRequest(settings.model, messages, temperature = 0.0, maxTokens = if (compact) 240 else 800, responseFormat = format), thinking)
                }) { response -> decode(response.body?.string().orEmpty()).choices.firstOrNull()?.message?.content?.let { parseWordResult(it, json) } }
            }
        }
    }
}

internal fun jsonObjectResponseFormatOrNull(enabled: Boolean) = if (enabled) ChatResponseFormat("json_object") else null

private fun String.addDictionaryFields(vararg additions: Pair<String, String>): String {
    val missing = additions.filter { (name, _) -> "\"$name\"" !in this }
    if (missing.isEmpty()) return this
    return trimEnd() + "\n\n" + missing.joinToString("\n") { (name, rule) -> "\"$name\": $rule" }
}

internal fun String.withDifficultyNotesContract(targetDisplay: String) = addDictionaryFields("difficulty_notes" to
    "Give at most three $targetDisplay notes for specialist, culture-specific or ambiguous terms and acronyms. Clarify the field, full form or usage. Keep the array empty for ordinary words and avoid repeating definitions.")

internal fun String.withLexicalDetailsContract(sourceDisplay: String) = addDictionaryFields(
    "inflections" to "List at most six applicable $sourceDisplay forms as label: form, including tense, number, comparison or declension. Use [] if none apply.",
    "synonyms" to "Give up to five established $sourceDisplay synonyms or near-synonyms. Use [] when uncertain.")

internal fun String.withGroupedSensesContract(sourceDisplay: String, targetDisplay: String): String {
    if ("\"senses\"" in this) return this
    return addDictionaryFields("lemma" to "Dictionary headword in $sourceDisplay, or an empty string.",
        "senses" to """List {"pos":"standard short part of speech","definitions":["$targetDisplay meaning"],"form_note":"$targetDisplay explanation or empty"}. Keep meanings with the part of speech they belong to. Do not pair independent lists by position.""")
}

private val posKeys = listOf("pos", "part_of_speech", "partOfSpeech", "word_class", "wordClass")
private val meaningKeys = listOf("definitions", "definition", "meanings", "meaning", "translations")
private val definitionLabels = listOf("definition", "meaning", "translation", "text", "value")
private val formsKeys = listOf("inflections", "inflection", "word_forms", "wordForms", "forms", "conjugations", "declensions")
private val synonymKeys = listOf("synonyms", "synonym", "similar_words", "similarWords", "near_synonyms", "nearSynonyms")
private val noteKeys = listOf("difficulty_notes", "difficultyNotes", "usage_notes", "usageNotes", "notes")
private val direct = setOf("phonetic","pronunciation","ipa","pos","part_of_speech","partOfSpeech","definitions","definition",
    "meanings","meaning","inflections","inflection","word_forms","wordForms","forms","synonyms","synonym","similar_words",
    "similarWords","lemma","senses")

private fun JsonElement?.wordText() = (this as? JsonPrimitive)?.contentOrNull?.takeIf(String::isNotBlank)
private fun JsonObject.field(keys: List<String>) = keys.firstNotNullOfOrNull { this[it].wordText() }.orEmpty()

private fun JsonObject.dictionaryList(names: List<String>, labels: List<String>): List<String> {
    val field = names.firstNotNullOfOrNull { this[it] } ?: return emptyList()
    fun read(item: JsonElement) = when (item) {
        is JsonObject -> item.field(labels).takeIf(String::isNotEmpty)
        else -> item.wordText()
    }
    return if (field is JsonArray) field.mapNotNull(::read) else listOfNotNull(read(field))
}

private fun firstDictionaryObject(source: String): String? {
    val start = source.indexOf('{')
    if (start < 0) return null
    var balance = 0
    var quoted = false
    var index = start
    while (index < source.length) {
        when (source[index++]) {
            '"' -> quoted = !quoted
            '\\' -> if (quoted) index++
            '{' -> if (!quoted) balance++
            '}' -> if (!quoted && --balance == 0) return source.substring(start, index)
        }
    }
    return null
}

internal fun parseWordResult(raw: String, json: Json): WordResult? {
    val packet = firstDictionaryObject(raw) ?: return null
    val envelope = try { json.parseToJsonElement(packet) as? JsonObject } catch (_: IllegalArgumentException) { null } ?: return null
    val body = if (envelope.keys.any(direct::contains)) envelope else
        listOf("data", "result", "word", "entry").firstNotNullOfOrNull { envelope[it] as? JsonObject } ?: envelope
    val senses = (body["senses"] as? JsonArray).orEmpty().mapNotNull {
        val row = it as? JsonObject ?: return@mapNotNull null
        WordSense(row.field(posKeys), row.dictionaryList(meaningKeys, definitionLabels),
            row.field(listOf("form_note", "formNote", "form", "inflection_note"))).normalizedOrNull()
    }.mergeByPartOfSpeech()
    val examplesNode = body["examples"] ?: body["example"]
    val exampleItems = if (examplesNode is JsonArray) examplesNode else listOfNotNull(examplesNode)
    val examples = exampleItems.mapNotNull { item ->
        if (item is JsonObject) {
            val src = item.field(listOf("src", "source", "original", "example"))
            val dst = item.field(listOf("dst", "target", "translation", "translated"))
            if (src.isEmpty() && dst.isEmpty()) null else ExamplePair(src, dst)
        } else item.wordText()?.let { ExamplePair(it, "") }
    }
    val heads = senses.map(WordSense::partOfSpeech).filter(String::isNotBlank).distinct()
    val meanings = senses.flatMap(WordSense::definitions).distinct()
    return WordResult(
        phonetic = body.field(listOf("phonetic","pronunciation","ipa","reading")),
        pos = heads.ifEmpty { body.dictionaryList(posKeys, listOf("pos","type","name","label","value","text")) },
        definitions = meanings.ifEmpty { body.dictionaryList(meaningKeys, definitionLabels) },
        lemma = body.field(listOf("lemma","base_form","baseForm","headword")),
        inflections = body.dictionaryList(formsKeys, listOf("form","inflection","value","text","word","label")),
        synonyms = body.dictionaryList(synonymKeys, listOf("word","synonym","term","value","text","label")),
        difficultyNotes = body.dictionaryList(noteKeys, listOf("note","description","text","value")),
        fallbackTranslation = body.field(listOf("fallback_translation","fallbackTranslation","translation")).takeIf(String::isNotEmpty),
        senses = senses, examples = examples,
    ).takeUnless(WordResult::isEmpty)
}
