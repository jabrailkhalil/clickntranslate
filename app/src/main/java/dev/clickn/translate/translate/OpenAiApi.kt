package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationVisualContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject

@Serializable
internal data class ChatRequest(
    val model: String,
    val messages: List<OpenAiRequestMessage>,
    val temperature: Double = 0.3,
    @SerialName("top_p") val topP: Double? = null,
    val stream: Boolean = false,
    @SerialName("max_tokens") val maxTokens: Int? = null,
    @SerialName("response_format") val responseFormat: ChatResponseFormat? = null,
)

@Serializable
internal data class OpenAiRequestMessage(val role: String, val content: JsonElement)

@Serializable
internal data class ChatResponseFormat(val type: String)

internal fun buildOpenAiUserContent(text: String, visualContext: RuntimeTranslationVisualContext?, imageDetail: String? = "auto"): JsonElement {
    if (visualContext == null) return JsonPrimitive(text)
    return buildJsonArray {
        addJsonObject {
            put("type", "text")
            put("text", text)
        }
        addJsonObject {
            put("type", "image_url")
            putJsonObject("image_url") {
                put("url", "data:" + visualContext.mimeType + ";base64," + visualContext.base64Data)
                if (!imageDetail.isNullOrBlank()) put("detail", imageDetail)
            }
        }
    }
}

internal fun buildOpenAiChatMessages(
    resolved: ResolvedOpenAiRequest,
    visualContext: RuntimeTranslationVisualContext? = null,
    imageDetail: String? = "auto",
): List<OpenAiRequestMessage> = buildList {
    add(OpenAiRequestMessage(role = "system", content = JsonPrimitive(resolved.systemMessage)))
    for (turn in resolved.conversationMessages) add(OpenAiRequestMessage(turn.role, JsonPrimitive(turn.content)))
    add(OpenAiRequestMessage(role = "user", content = buildOpenAiUserContent(resolved.userMessage, visualContext, imageDetail)))
}

private val incompleteFinishReasons = setOf("length", "content_filter", "tool_calls", "function_call")

private fun checkCompletion(reason: String?, refusal: String?, tools: JsonElement?, function: JsonElement?) {
    val problem = when {
        reason in incompleteFinishReasons -> reason
        !refusal.isNullOrBlank() -> "refusal"
        tools is JsonArray && tools.isNotEmpty() -> "tool_calls"
        function is JsonObject && function.isNotEmpty() -> "function_call"
        else -> null
    }
    if (problem != null) throw TranslationException("Translation incomplete ($problem)")
}

private fun checkProviderError(error: JsonElement?) {
    if (error == null || error == JsonNull) return
    val detail = when (error) {
        is JsonObject -> listOf("code", "type", "message").mapNotNull { key ->
            (error[key] as? JsonPrimitive)?.contentOrNull?.takeIf(String::isNotBlank)
        }.distinct().joinToString(": ")
        is JsonPrimitive -> error.contentOrNull.orEmpty()
        else -> ""
    }.take(240)
    throw TranslationException(detail.ifBlank { "Translation provider returned an error" })
}

@Serializable
internal data class ChatMessage(val role: String, val content: String) {
    private val refusal: String? = null
    @SerialName("tool_calls") private val tools: JsonElement? = null
    @SerialName("function_call") private val function: JsonElement? = null

    fun checkText(reason: String?) = checkCompletion(reason, refusal, tools, function)
}

@Serializable
internal data class ChatResponse(
    val id: String? = null,
    val choices: List<ChatChoice> = emptyList(),
    val usage: ChatUsage? = null,
) {
    private val error: JsonElement? = null

    init {
        checkProviderError(error)
        choices.firstOrNull()?.let { choice ->
            if (choice.message == null) checkCompletion(choice.finishReason, null, null, null)
            else choice.message.checkText(choice.finishReason)
        }
    }
}

@Serializable
internal data class ChatUsage(
    @SerialName("prompt_tokens") val promptTokens: Int? = null,
    @SerialName("completion_tokens") val completionTokens: Int? = null,
    @SerialName("total_tokens") val totalTokens: Int? = null,
)

@Serializable
internal data class ChatChoice(
    val index: Int = 0,
    val message: ChatMessage? = null,
    @SerialName("finish_reason") val finishReason: String? = null,
)

@Serializable
internal data class ChatStreamChunk(
    val id: String? = null,
    val choices: List<ChatStreamChoice> = emptyList(),
    val usage: ChatUsage? = null,
) {
    private val error: JsonElement? = null
    fun checkTextCompletion() {
        checkProviderError(error)
        val first = choices.firstOrNull() ?: return
        val delta = first.delta
        if (delta == null) checkCompletion(first.finishReason, null, null, null)
        else delta.checkText(first.finishReason)
    }
}

@Serializable
internal data class ChatStreamChoice(
    val index: Int = 0,
    val delta: ChatStreamDelta? = null,
    @SerialName("finish_reason") val finishReason: String? = null,
)

@Serializable
internal data class ChatStreamDelta(val role: String? = null, val content: String? = null) {
    private val refusal: String? = null
    @SerialName("tool_calls") private val tools: JsonElement? = null
    @SerialName("function_call") private val function: JsonElement? = null

    fun checkText(reason: String?) = checkCompletion(reason, refusal, tools, function)
}

internal sealed interface OpenAiStreamEvent {
    data class Data(val content: String, val finishReason: String?, val usage: ChatUsage? = null) : OpenAiStreamEvent
    data class Malformed(val payload: String) : OpenAiStreamEvent
    data object KeepAlive : OpenAiStreamEvent
    data object Done : OpenAiStreamEvent
    data object Ignore : OpenAiStreamEvent
}

internal fun parseOpenAiStreamLine(line: String, json: Json): OpenAiStreamEvent {
    if (line.startsWith(':')) return OpenAiStreamEvent.KeepAlive
    if (!line.startsWith("data:")) return OpenAiStreamEvent.Ignore
    val payload = line.substring(5).trim()
    if (payload == "[DONE]") return OpenAiStreamEvent.Done
    val chunk = try {
        json.decodeFromString<ChatStreamChunk>(payload)
    } catch (_: IllegalArgumentException) {
        return OpenAiStreamEvent.Malformed(payload)
    }
    chunk.checkTextCompletion()
    val first = chunk.choices.firstOrNull()
    return OpenAiStreamEvent.Data(first?.delta?.content.orEmpty(), first?.finishReason, chunk.usage)
}

@Serializable
internal data class ModelsResponse(val data: List<ModelInfo> = emptyList())

@Serializable
internal data class ModelInfo(val id: String? = null)
