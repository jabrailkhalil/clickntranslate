package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationVisualContext
import dev.clickn.translate.data.Settings
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

internal const val ANTHROPIC_API_VERSION = "2023-06-01"
private val anthropicJson = "application/json".toMediaType()

@Serializable
internal data class AnthropicMessageRequest(
    val model: String,
    @SerialName("max_tokens") val maxTokens: Int,
    val messages: List<AnthropicInputMessage>,
    val system: String,
    val temperature: Double,
    @SerialName("top_p") val topP: Double? = null,
    val stream: Boolean,
)

@Serializable
internal data class AnthropicInputMessage(val role: String, val content: JsonElement)

@Serializable
internal data class AnthropicUsage(
    @SerialName("input_tokens") val inputTokens: Int? = null,
    @SerialName("output_tokens") val outputTokens: Int? = null,
)

internal fun mergeAnthropicUsage(previous: AnthropicUsage?, next: AnthropicUsage): AnthropicUsage =
    AnthropicUsage(next.inputTokens ?: previous?.inputTokens, next.outputTokens ?: previous?.outputTokens)

internal data class ParsedAnthropicResponse(val text: String, val usage: AnthropicUsage?)

internal sealed interface AnthropicStreamEvent {
    data class Text(val value: String) : AnthropicStreamEvent
    data class Metrics(val usage: AnthropicUsage) : AnthropicStreamEvent
    data class Error(val detail: String) : AnthropicStreamEvent
    data class Malformed(val payload: String) : AnthropicStreamEvent
    data object Stop : AnthropicStreamEvent
    data object Ignore : AnthropicStreamEvent
}

private fun anthropicRequest(settings: Settings, resource: String, stream: Boolean): Request.Builder {
    val base = settings.anthropicBaseUrl.trim().toHttpUrl()
    val directory = base.encodedPath.trimEnd('/')
    val versioned = if (directory.endsWith("/v1")) directory else "$directory/v1"
    return Request.Builder().url(base.newBuilder().encodedPath("$versioned/$resource").build())
        .header("x-api-key", settings.anthropicApiKey)
        .header("anthropic-version", ANTHROPIC_API_VERSION)
        .header("Accept", if (stream) "text/event-stream" else "application/json")
}

internal fun buildAnthropicMessageRequest(
    settings: Settings,
    systemPrompt: String,
    userText: String,
    maxTokens: Int,
    temperature: Double,
    stream: Boolean,
    json: Json,
    topP: Double? = null,
    thinkingControl: OpenAiThinkingControl? = null,
    conversationMessages: List<ResolvedConversationMessage> = emptyList(),
    visualContext: RuntimeTranslationVisualContext? = null,
): Request {
    val turns = buildList {
        for (turn in conversationMessages) add(AnthropicInputMessage(turn.role, JsonPrimitive(turn.content)))
        val userContent = if (visualContext == null) JsonPrimitive(userText) else buildJsonArray {
            addJsonObject {
                put("type", "image")
                putJsonObject("source") {
                    put("type", "base64")
                    put("media_type", visualContext.mimeType)
                    put("data", visualContext.base64Data)
                }
            }
            addJsonObject { put("type", "text"); put("text", userText) }
        }
        add(AnthropicInputMessage("user", userContent))
    }
    val request = AnthropicMessageRequest(settings.anthropicModel, maxTokens, turns, systemPrompt, temperature, topP, stream)
    val serialized = json.encodeToString(AnthropicMessageRequest.serializer(), request)
    val payload = thinkingControl?.let { RemoteThinkingPolicy.mergeIntoPayload(serialized, it, json) } ?: serialized
    return anthropicRequest(settings, "messages", stream)
        .header("Content-Type", "application/json")
        .post(payload.toRequestBody(anthropicJson))
        .build()
}

internal fun buildAnthropicModelsRequest(settings: Settings): Request = anthropicRequest(settings, "models", false).build()

@Serializable
private data class ContentBlock(val type: String = "", val text: String? = null)

@Serializable
private data class MessageBody(
    val content: List<ContentBlock> = emptyList(),
    val usage: AnthropicUsage? = null,
    @SerialName("stop_reason") val stopReason: String? = null,
)

@Serializable
private data class ModelList(val data: List<ModelEntry> = emptyList())

@Serializable
private data class ModelEntry(val id: String? = null)

@Serializable
private data class ProviderError(val type: String = "", val message: String = "")

@Serializable
private data class FailureBody(val error: ProviderError? = null, @SerialName("request_id") val requestId: String? = null)

@Serializable
private data class MessageDelta(val type: String = "", val text: String? = null, @SerialName("stop_reason") val stopReason: String? = null)

@Serializable
private data class StreamMessage(val usage: AnthropicUsage? = null)

@Serializable
private data class MessageEvent(
    val type: String = "",
    @SerialName("content_block") val block: ContentBlock? = null,
    val delta: MessageDelta? = null,
    val message: StreamMessage? = null,
    val usage: AnthropicUsage? = null,
    val error: ProviderError? = null,
    @SerialName("request_id") val requestId: String? = null,
)

private inline fun <reified T> Json.readMessage(raw: String): T? =
    try { decodeFromString<T>(raw) } catch (_: IllegalArgumentException) { null }

private fun incompleteReason(reason: String?): String? = when (reason) {
    "max_tokens", "model_context_window_exceeded", "refusal", "tool_use", "pause_turn" ->
        "Anthropic translation incomplete ($reason)"
    else -> null
}

internal fun parseAnthropicResponse(raw: String, json: Json): ParsedAnthropicResponse? {
    val response = json.readMessage<MessageBody>(raw) ?: return null
    incompleteReason(response.stopReason)?.let { throw TranslationException(it) }
    val text = buildString {
        for (block in response.content) if (block.type == "text" && block.text != null) append(block.text)
    }.trim()
    return if (text.isEmpty()) null else ParsedAnthropicResponse(text, response.usage)
}

internal fun parseAnthropicResponseText(raw: String, json: Json): String? = parseAnthropicResponse(raw, json)?.text

internal fun parseAnthropicModelIds(raw: String, json: Json): List<String> =
    json.readMessage<ModelList>(raw)?.data.orEmpty().mapNotNull { it.id?.takeUnless(String::isBlank) }.distinct()

private fun formatAnthropicFailure(error: ProviderError?, requestId: String?, raw: String): String {
    val fields = listOfNotNull(error?.type?.takeUnless(String::isBlank), error?.message?.takeUnless(String::isBlank))
    if (fields.isEmpty()) return raw.trim().take(200).ifEmpty { "empty response body" }
    val detail = fields.joinToString(": ")
    return if (requestId.isNullOrBlank()) detail else "$detail ($requestId)"
}

internal fun anthropicErrorDetail(raw: String, json: Json): String {
    val body = json.readMessage<FailureBody>(raw)
    return formatAnthropicFailure(body?.error, body?.requestId, raw)
}

internal fun parseAnthropicStreamEvent(raw: String, json: Json): AnthropicStreamEvent {
    if (raw == "[DONE]") return AnthropicStreamEvent.Stop
    val event = json.readMessage<MessageEvent>(raw) ?: return AnthropicStreamEvent.Malformed(raw)
    return when (event.type) {
        "message_stop" -> AnthropicStreamEvent.Stop
        "error" -> AnthropicStreamEvent.Error(formatAnthropicFailure(event.error, event.requestId, raw))
        "message_start" -> event.message?.usage?.let(AnthropicStreamEvent::Metrics) ?: AnthropicStreamEvent.Ignore
        "message_delta" -> {
            val problem = incompleteReason(event.delta?.stopReason)
            if (problem != null) AnthropicStreamEvent.Error(problem)
            else event.usage?.let(AnthropicStreamEvent::Metrics) ?: AnthropicStreamEvent.Ignore
        }
        "content_block_start", "content_block_delta" -> {
            val text = if (event.type == "content_block_start") event.block?.takeIf { it.type == "text" }?.text
                else event.delta?.takeIf { it.type == "text_delta" }?.text
            if (text.isNullOrEmpty()) AnthropicStreamEvent.Ignore else AnthropicStreamEvent.Text(text)
        }
        else -> AnthropicStreamEvent.Ignore
    }
}
