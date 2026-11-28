package dev.clickn.translate.tts

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.withApiTimeout
import dev.clickn.translate.translate.awaitTranslationPayload
import java.io.IOException
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient

internal const val VOICE_DESIGN_SYSTEM_PROMPT =
    "Write one short casting description for a synthetic speaking voice. Use the requested output language. " +
    "Choose gender and age only when they follow from the request. Describe register, pace, articulation, " +
    "accent and emotion in concrete terms a voice actor could perform. Avoid studio effects such as " +
    "reverb, echo, EQ, compression. Return just one coherent description without quoting the brief."

internal const val MINIMAX_VOICE_DESIGN_SYSTEM_PROMPT =
    "Write the prompt field for MiniMax /v1/voice_design in the requested language. Start with the speaker's " +
    "role or persona, then specify the audible qualities that make the voice recognizable, including pitch, " +
    "cadence, accent or emotional range where relevant. Return one to four sentences of casting direction."

internal const val MIMO_STYLE_SYSTEM_PROMPT =
    "Produce a delivery instruction for the MiMo speech service. It will be sent as role=user content; " +
    "the separate role=assistant synthesis text supplies the words to speak. Preserve any Role, Scene, and Direction " +
    "from the brief. Describe pace, pauses, stress and feeling in the requested language. Return only the instruction."

internal fun canGenerateVoiceDesignPrompt(draft: String, generating: Boolean) = !generating && draft.isNotBlank()
internal fun canPolishMimoStyleInstruction(draft: String, generating: Boolean) = canGenerateVoiceDesignPrompt(draft, generating)

private enum class VoiceBrief(val instruction: String, val tag: String, val size: Int, val tokens: Int, val heat: Double) {
    DESIGN(VOICE_DESIGN_SYSTEM_PROMPT, "voice_intent", 1200, 300, 0.7),
    MINIMAX(MINIMAX_VOICE_DESIGN_SYSTEM_PROMPT, "voice_intent", 1200, 300, 0.7),
    DELIVERY(MIMO_STYLE_SYSTEM_PROMPT, "style_intent", 4000, 900, 0.6);

    fun payload(draft: String, model: String, language: String): String {
        val description = draft.trim().ifEmpty {
            require(this == DESIGN) { "A voice description is required" }
            "Describe a versatile, natural voice with clear diction."
        }
        val content = description.limitUtf16(size).replace("</$tag>", "[/$tag]", ignoreCase = true)
        val locale = language.trim().ifEmpty { "zh-CN" }
        return buildJsonObject {
            put("model", model.trim())
            put("temperature", heat)
            put("max_tokens", tokens)
            put("stream", false)
            putJsonArray("messages") {
                addJsonObject { put("role", "system"); put("content", instruction) }
                addJsonObject {
                    put("role", "user")
                    put("content", "Output language: $locale\n<$tag>\n$content\n</$tag>")
                }
            }
        }.toString()
    }
}

private fun String.limitUtf16(maximum: Int): String {
    if (length <= maximum) return this
    val end = if (this[maximum - 1].isHighSurrogate() && this[maximum].isLowSurrogate()) maximum - 1 else maximum
    return substring(0, end)
}

internal fun voiceDesignChatEndpointOrNull(raw: String): String? {
    val url = raw.trim().toHttpUrlOrNull() ?: return null
    val path = url.encodedPath.trimEnd('/')
    val target = when {
        path.isEmpty() -> "/v1/chat/completions"
        path.endsWith("/chat/completions", ignoreCase = true) -> path
        else -> "$path/chat/completions"
    }
    return url.newBuilder().encodedPath(target).build().toString()
}

internal fun buildVoiceDesignPromptPayload(draft: String, model: String, outputLanguageTag: String): String =
    VoiceBrief.DESIGN.payload(draft, model, outputLanguageTag)

internal fun buildMiniMaxVoiceDesignPromptPayload(draft: String, model: String, outputLanguageTag: String): String =
    VoiceBrief.MINIMAX.payload(draft, model, outputLanguageTag)

internal fun buildMimoStylePromptPayload(draft: String, model: String, outputLanguageTag: String): String =
    VoiceBrief.DELIVERY.payload(draft, model, outputLanguageTag)

private const val fence = "```"
private val plainTextFenceLabels = setOf("text", "plaintext")

private fun cleanedInstruction(raw: String, limit: Int): String? {
    var value = raw.trim()
    if (value.length >= fence.length * 2 && value.startsWith(fence) && value.endsWith(fence)) {
        value = value.substring(fence.length, value.length - fence.length).trim()
        if (value.substringBefore('\n').trimEnd('\r').lowercase() in plainTextFenceLabels) {
            value = value.substringAfter('\n', "").trim()
        }
    }
    if (value.length > 1 && value.first() == value.last() && value.first() in "\"'") {
        value = value.substring(1, value.lastIndex).trim()
    }
    return value.limitUtf16(limit).ifEmpty { null }
}

internal fun normalizeVoiceDesignPrompt(raw: String) = cleanedInstruction(raw, VoiceBrief.DESIGN.size)
internal fun normalizeMimoStyleInstruction(raw: String) = cleanedInstruction(raw, VoiceBrief.DELIVERY.size)

private fun JsonElement?.plainString() = (this as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

private fun decodeInstruction(raw: String, json: Json, kind: VoiceBrief): String {
    val response = runCatching { json.parseToJsonElement(raw) as? JsonObject }.getOrNull()
        ?: throw IOException("Voice service response is not valid JSON")
    val failure = response["error"]
    val message = (failure as? JsonObject)?.get("message").plainString() ?: failure.plainString()
    if (!message.isNullOrBlank()) throw IOException(shortSpeechFailureDetail(message))
    val choice = (response["choices"] as? JsonArray)?.firstOrNull() as? JsonObject
    val content = (choice?.get("message") as? JsonObject)?.get("content")
    val text = content.plainString() ?: (content as? JsonArray)?.joinToString("") { part ->
        (part as? JsonObject)?.get("text").plainString().orEmpty()
    }
    return cleanedInstruction(text.orEmpty(), kind.size) ?: throw IOException("Voice service returned an empty instruction")
}

internal fun decodeVoiceDesignPromptResponse(raw: String, json: Json = Json) = decodeInstruction(raw, json, VoiceBrief.DESIGN)
internal fun decodeMimoStylePromptResponse(raw: String, json: Json = Json) = decodeInstruction(raw, json, VoiceBrief.DELIVERY)

@Singleton
class VoiceDesignPromptGenerator @Inject constructor(private val client: OkHttpClient, private val json: Json) {
    suspend fun generate(draft: String, settings: Settings, outputLanguageTag: String) =
        request(VoiceBrief.DESIGN, draft, settings, outputLanguageTag)

    suspend fun generateMiniMaxDescription(draft: String, settings: Settings, outputLanguageTag: String) =
        request(VoiceBrief.MINIMAX, draft, settings, outputLanguageTag)

    suspend fun polishStyleInstruction(draft: String, settings: Settings, outputLanguageTag: String) =
        request(VoiceBrief.DELIVERY, draft, settings, outputLanguageTag)

    private suspend fun request(kind: VoiceBrief, draft: String, settings: Settings, language: String): String {
        val model = settings.model.trim()
        check(model.isNotEmpty()) { "OpenAI-compatible model is required" }
        val endpoint = checkNotNull(voiceDesignChatEndpointOrNull(settings.baseUrl)) { "OpenAI-compatible Base URL is required" }
        val key = settings.apiKey.trim()
        check(key.isNotEmpty()) { "OpenAI-compatible API Key is required" }
        val body = kind.payload(draft, model, language)
        val request = SpeechHttpRequest(endpoint, body, SpeechWireFormat.GENERIC, key).request()
        return client.withApiTimeout(settings.apiTimeoutSeconds).newCall(request).awaitTranslationPayload(
            onHttpError = { status, _ -> IOException("Voice service HTTP $status") },
            parse = { response -> decodeInstruction(response, json, kind) },
        )
    }
}
