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
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

@Singleton
class AnthropicTranslator @Inject constructor(
    @ApplicationContext private val appContext: Context, private val client: OkHttpClient,
    private val json: Json, cache: TranslationCache, private val performanceDiagnostics: RuntimePerformanceDiagnostics,
) : Translator {
    private val localizedStrings by lazy { AppLocalePrefs.live(appContext, updateDefault = false) }
    private val session = RemoteLlmSession(RemoteLlmFamily.ANTHROPIC, json, cache, { Languages.nameOf(appContext, it) },
        { settings -> invalid(settings)?.let { throw TranslationException(localizedStrings.getString(it)) } }, ::exchange)
    override val supportsStructuredContextBatch = true
    override fun handlesTranslationFailureRetry(settings: Settings) = session.shared(settings)
    override fun batchPromptScope(settings: Settings) =
        if (session.shared(settings)) BatchPromptScope.SHARED_PAGE else BatchPromptScope.ISOLATED_ITEMS
    override suspend fun translate(source: String, settings: Settings) = session.translate(source, settings)
    override fun translateStream(source: String, settings: Settings) = session.stream(source, settings)
    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> =
        if (session.shared(settings)) session.page(sources, settings) {} else super.translateBatch(sources, settings)
    override suspend fun translateBatchIncremental(sources: List<String>, settings: Settings, onUpdate: (BatchTranslationUpdate) -> Unit) =
        if (session.shared(settings)) session.page(sources, settings, onUpdate) else super.translateBatchIncremental(sources, settings, onUpdate)

    private fun invalid(settings: Settings, modelRequired: Boolean = true): Int? = when {
        settings.anthropicBaseUrl.isBlank() -> R.string.err_anthropic_no_base_url
        settings.anthropicApiKey.isBlank() -> R.string.err_anthropic_no_api_key
        modelRequired && settings.anthropicModel.isBlank() -> R.string.err_anthropic_no_model
        else -> null
    }

    private fun error(response: Response): String =
        "HTTP ${response.code}: ${anthropicErrorDetail(response.body?.string().orEmpty(), json)}"

    private suspend fun exchange(settings: Settings, prompt: ResolvedOpenAiRequest, stream: Boolean, trace: RemoteExchange,
                                 emit: (suspend (String) -> Unit)?): String {
        val image = settings.runtimeTranslationVisualContext.takeIf { trace.action == RemoteLlmAction.PAGE }
        val request = buildAnthropicMessageRequest(settings, prompt.systemMessage, prompt.userMessage, prompt.maxTokens ?: 4096,
            prompt.temperature, stream, json, prompt.topP, RemoteThinkingPolicy.anthropic(settings.openAiRequestOptions),
            prompt.conversationMessages, visualContext = image)
        trace.outbound(request)
        return client.withApiTimeout(prompt.timeoutSeconds).newCall(request).executeForTranslation().use { response ->
            if (!response.isSuccessful) {
                val message = error(response)
                if (image != null && VisualRequestFallbackPolicy.shouldRetryWithoutImage(response.code)) throw VisualContextRejectedException(message)
                throw TranslationException(message)
            }
            if (!stream) {
                val parsed = parseAnthropicResponse(response.body?.string().orEmpty(), json) ?: noText()
                metrics(trace, parsed.usage, null)
                return@use parsed.text
            }
            val wire = response.body?.source() ?: throw TranslationException(localizedStrings.getString(R.string.err_anthropic_empty_body))
            val text = StringBuilder()
            var usage: AnthropicUsage? = null
            var first: Long? = null
            while (true) {
                val line = wire.readUtf8Line() ?: break
                if (!line.startsWith("data:")) continue
                when (val event = parseAnthropicStreamEvent(line.substring(5).trim(), json)) {
                    is AnthropicStreamEvent.Text -> {
                        if (first == null) first = trace.elapsedMs()
                        text.append(event.value)
                        if (emit != null) emit(text.toString())
                    }
                    is AnthropicStreamEvent.Metrics -> usage = mergeAnthropicUsage(usage, event.usage)
                    is AnthropicStreamEvent.Error -> throw TranslationException("Anthropic stream error: ${event.detail}")
                    is AnthropicStreamEvent.Malformed -> trace.malformed(event.payload)
                    AnthropicStreamEvent.Ignore -> Unit
                    AnthropicStreamEvent.Stop -> break
                }
            }
            if (text.isNotEmpty()) metrics(trace, usage, first)
            val raw = text.toString()
            if (trace.action == RemoteLlmAction.PAGE) raw.trim().takeIf(String::isNotEmpty) ?: noText() else raw
        }
    }

    private fun noText(): Nothing = throw TranslationException(localizedStrings.getString(R.string.err_anthropic_no_text))
    private fun metrics(trace: RemoteExchange, usage: AnthropicUsage?, first: Long?) =
        performanceDiagnostics.recordLlmInference(firstTokenMs = first, totalMs = trace.elapsedMs(),
            inputTokens = usage?.inputTokens, outputTokens = usage?.outputTokens)

    override suspend fun testConnection(settings: Settings): TestResult = withContext(Dispatchers.IO) {
        invalid(settings, modelRequired = false)?.let { return@withContext TestResult(false, localizedStrings.getString(it)) }
        val http = client.withApiTimeout(settings.apiTimeoutSeconds)
        val models = remoteOptional {
            http.newCall(buildAnthropicModelsRequest(settings)).executeForTranslation().use { response ->
                if (response.isSuccessful) parseAnthropicModelIds(response.body?.string().orEmpty(), json) else emptyList()
            }
        }.orEmpty()
        if (models.isNotEmpty()) return@withContext TestResult(true, localizedStrings.getString(R.string.settings_test_ok_anthropic_models_format, models.size), models)
        invalid(settings)?.let { return@withContext TestResult(false, localizedStrings.getString(it)) }
        try {
            val start = System.nanoTime()
            val request = buildAnthropicMessageRequest(settings, "Connectivity check.", "Reply OK", 1, 0.0, false, json,
                thinkingControl = RemoteThinkingPolicy.anthropic(settings.openAiRequestOptions.copy(thinkingModeEnabled = false)))
            http.newCall(request).executeForTranslation().use {
                if (!it.isSuccessful) TestResult(false, error(it)) else TestResult(true,
                    localizedStrings.getString(R.string.settings_test_ok_anthropic_message_format, settings.anthropicModel,
                        ((System.nanoTime() - start) / 1_000_000).toInt()))
            }
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (e: Exception) { TestResult(false, e.message ?: e.javaClass.simpleName) }
    }

    override suspend fun translateWord(source: String, settings: Settings) = lookup(source, settings, false)
    override suspend fun translateWordCompact(source: String, settings: Settings) = lookup(source, settings, true)

    private suspend fun lookup(source: String, settings: Settings, compact: Boolean): WordResult? {
        val text = source.trim()
        if (text.isEmpty() || invalid(settings) != null) return null
        val sourceDisplay = Languages.nameOf(appContext, settings.sourceLang)
        val targetDisplay = Languages.nameOf(appContext, settings.targetLang)
        val contract = if (compact) compactDictionaryPrompt(sourceDisplay, targetDisplay) else
            fullDictionaryPrompt(sourceDisplay, targetDisplay) + settings.runtimeTranslationContext
        val call = buildAnthropicMessageRequest(settings, contract, text, if (compact) 240 else 800, 0.0, false, json,
            thinkingControl = RemoteThinkingPolicy.anthropic(settings.openAiRequestOptions), visualContext = session.visualContext(settings))
        val action = if (compact) RemoteLlmAction.COMPACT_DICTIONARY else RemoteLlmAction.DICTIONARY
        RemoteExchange(RemoteLlmFamily.ANTHROPIC, action, false).outbound(call)
        val raw = withContext(Dispatchers.IO) {
            remoteOptional {
                client.withApiTimeout(settings.apiTimeoutSeconds).newCall(call).executeForTranslation().use { response ->
                    if (!response.isSuccessful) null else parseAnthropicResponseText(response.body?.string().orEmpty(), json)
                }
            }
        } ?: return null
        return parseWordResult(raw, json)
    }
}
