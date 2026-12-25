package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.Request
import timber.log.Timber

internal enum class RemoteLlmFamily(val engine: TranslatorEngine) {
    OPENAI(TranslatorEngine.OPENAI), ANTHROPIC(TranslatorEngine.ANTHROPIC)
}
internal enum class RemoteLlmAction(val wireName: String) {
    TEXT("translation"), PAGE("translation_batch"), DICTIONARY("dictionary"), COMPACT_DICTIONARY("dictionary_compact")
}

internal class RemoteExchange(val family: RemoteLlmFamily, val action: RemoteLlmAction, private val stream: Boolean) {
    private val id = UUID.randomUUID().toString().take(8)
    private val start = System.nanoTime()
    private var malformedCount = 0
    fun elapsedMs() = (System.nanoTime() - start) / 1_000_000L
    fun outbound(request: Request) = TranslationRequestAudit.log(id, family.name, action.wireName, stream, request)
    fun inboundPage(body: String) = TranslationRequestAudit.logStructuredResponse(id, family.name, body)
    fun malformed(data: String) {
        if (++malformedCount <= 3) TranslationRequestAudit.logMalformedStreamEvent(id, family.name, malformedCount, data)
    }
}

internal typealias ExchangeText = suspend (Settings, ResolvedOpenAiRequest, Boolean, RemoteExchange, (suspend (String) -> Unit)?) -> String

internal class RemoteLlmSession(
    private val family: RemoteLlmFamily,
    private val json: Json,
    private val cache: TranslationCache,
    private val language: (String) -> String,
    private val validate: (Settings) -> Unit,
    private val send: ExchangeText,
) {
    // Copied settings may keep a prepared image across a route or switch change.
    // Check both before using the image in a payload or cache key.
    fun visualContext(settings: Settings) = settings.runtimeTranslationVisualContext?.takeIf {
        settings.translatorEngine == family.engine && TranslationVisualContextPolicy.shouldPrepare(settings)
    }

    private fun forRequest(settings: Settings): Settings =
        if (settings.runtimeTranslationVisualContext == null || visualContext(settings) != null) settings
        else settings.copy(runtimeTranslationVisualContext = null)

    fun shared(settings: Settings): Boolean = visualContext(settings) != null ||
        settings.runtimeTranslationPromptContext.currentPage.isNotEmpty()

    private fun resolve(text: String, settings: Settings, suffix: String, prepared: Boolean): ResolvedOpenAiRequest {
        val page = settings.runtimeTranslationPromptContext
        val request = OpenAiRequestPolicy.resolve(text, settings.promptTemplate, language(settings.sourceLang),
            language(settings.targetLang), suffix, settings.openAiRequestOptions, settings.apiTimeoutSeconds,
            textAlreadyPrepared = prepared, conversationHistory = if (page.currentPage.isEmpty()) page.previousFrame else emptyList())
        val visual = settings.runtimeTranslationVisualContext ?: return request
        val suffixKey = if (family == RemoteLlmFamily.OPENAI) ":" + settings.openAiRequestOptions.imageDetailWireValue().orEmpty() else ""
        return request.copy(visualContextFingerprint = "visual:v${visual.promptVersion}:${visual.sha256}:${visual.combineIntoSingleOutput}$suffixKey")
    }

    suspend fun translate(text: String, settings: Settings): String? = withContext(Dispatchers.IO) { one(text, settings, null) }
    fun stream(text: String, settings: Settings) = flow { one(text, settings) { emit(it) } }.flowOn(Dispatchers.IO)

    private suspend fun one(source: String, supplied: Settings, emit: (suspend (String) -> Unit)?): String? {
        val text = source.trim()
        if (text.isEmpty()) return null
        val settings = forRequest(supplied)
        validate(settings)
        val prompt = resolve(text, settings, settings.runtimeTranslationContext, false)
        val key = if (TranslationCachePolicy.isEnabled(settings)) {
            val model = when (family) {
                RemoteLlmFamily.OPENAI -> remoteTranslationModelFingerprint("openai", settings.baseUrl, settings.apiKey, settings.model)
                RemoteLlmFamily.ANTHROPIC -> remoteTranslationModelFingerprint("anthropic", settings.anthropicBaseUrl, settings.anthropicApiKey, settings.anthropicModel)
            }
            cache.key(text, model, settings.targetLang, prompt.cacheFingerprint)
        } else null
        key?.let { cache.get(it, settings) }?.let { cached -> emit?.invoke(cached); return cached }
        val streaming = emit != null
        val value = send(settings, prompt, streaming, RemoteExchange(family, RemoteLlmAction.TEXT, streaming), emit)
        if (key != null) cache.put(key, value, settings)
        return value
    }

    suspend fun page(sources: List<String>, supplied: Settings, onUpdate: (BatchTranslationUpdate) -> Unit): List<String?> {
        if (sources.isEmpty()) return emptyList()
        val settings = forRequest(supplied)
        validate(settings)
        val capability = when (family) {
            RemoteLlmFamily.OPENAI -> RemoteStructuredOutputCapability.openAiKey(settings)
            RemoteLlmFamily.ANTHROPIC -> RemoteStructuredOutputCapability.anthropicKey(settings)
        }
        return translateRemotePage(sources, settings, json, family.name, capability, onUpdate, ::translate) { attempt ->
            withContext(Dispatchers.IO) { pageAttempt(attempt, settings) }
        }
    }

    private suspend fun pageAttempt(attempt: StructuredBatchAttempt, original: Settings): String {
        var settings = original
        while (true) {
            val visual = settings.runtimeTranslationVisualContext
            val context = settings.runtimeTranslationPromptContext
            val options = settings.openAiRequestOptions
            val source = if (visual == null) StructuredBatchPromptPolicy.buildUserPayload(attempt, options)
                else VisualTranslationPromptPolicy.buildUserPayload(visual, attempt.activeIds)
            val contract = if (visual == null) StructuredBatchPromptPolicy.buildSystemSuffix(context, options, activeSources = attempt.allSources)
                else VisualTranslationPromptPolicy.buildSystemSuffix(visual, context, options, activeSources = attempt.allSources)
            val stream = settings.streamingTranslate
            val trace = RemoteExchange(family, RemoteLlmAction.PAGE, stream)
            val result = try { send(settings, resolve(source, settings, contract, true), stream, trace, null) }
            catch (failure: VisualContextRejectedException) {
                if (visual == null) throw failure
                settings = settings.copy(runtimeTranslationVisualContext = null)
                continue
            }
            trace.inboundPage(result)
            if (visual == null) return result
            val parsed = VisualTranslationResponsePolicy.validateAndNormalize(result, visual, attempt.activeIndexes, json)
            Timber.i("%s visual translation completed=%s sourceIds=%s", family, parsed.complete, parsed.orderedIds)
            if (parsed.complete) return parsed.normalizedPayload ?: result
            settings = settings.copy(runtimeTranslationVisualContext = null)
        }
    }
}

internal suspend inline fun <T> remoteOptional(action: () -> T): T? = try { action() }
    catch (stopped: CancellationException) { throw stopped } catch (_: Exception) { null }
