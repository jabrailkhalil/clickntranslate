package dev.clickn.translate.tts

import android.net.Uri
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

internal const val MINIMAX_AUDIO_MAX_BYTES = 20L * 1024 * 1024
internal const val MINIMAX_CLONE_AUDIO_MIN_DURATION_MS = 10_000L
internal const val MINIMAX_CLONE_AUDIO_MAX_DURATION_MS = 300_000L
internal const val MINIMAX_PROMPT_AUDIO_MAX_DURATION_MS = 8_000L

internal enum class MiniMaxManagedVoiceType(val apiId: String) {
    CLONING("voice_cloning"), GENERATION("voice_generation")
}

internal data class MiniMaxManagedVoice(
    val voiceId: String,
    val type: MiniMaxManagedVoiceType,
    val description: List<String> = emptyList(),
    val createdTime: String = "",
) {
    val searchableText: String get() = (listOf(voiceId, type.apiId) + description).joinToString("\n").lowercase()
}

internal data class MiniMaxVoiceCloneRequest(
    val baseUrl: String,
    val apiKey: String,
    val sourceAudioUri: Uri,
    val voiceId: String,
    val promptAudioUri: Uri? = null,
    val promptText: String = "",
    val textValidation: String = "",
    val needNoiseReduction: Boolean = false,
    val needVolumeNormalization: Boolean = false,
)

internal data class MiniMaxVoiceDesignRequest(
    val baseUrl: String,
    val apiKey: String,
    val prompt: String,
    val previewText: String,
    val customVoiceId: String = "",
)

internal data class MiniMaxVoiceCreationResult(val voice: MiniMaxManagedVoice, val previewAudio: String? = null)

internal data class MiniMaxAudioMetadata(
    val displayName: String?,
    val mimeType: String?,
    val sizeBytes: Long?,
    val durationMs: Long?,
)

internal enum class MiniMaxAudioPurpose(val apiId: String) { VOICE_CLONE("voice_clone"), PROMPT_AUDIO("prompt_audio") }
internal enum class MiniMaxAudioValidationError { UNSUPPORTED_FORMAT, FILE_TOO_LARGE, CLONE_TOO_SHORT, CLONE_TOO_LONG, PROMPT_TOO_LONG }
internal enum class MiniMaxVoiceIdValidationError { TOO_SHORT, TOO_LONG, INVALID_FIRST_CHARACTER, INVALID_CHARACTER, INVALID_LAST_CHARACTER }
internal class MiniMaxAudioValidationException(val reason: MiniMaxAudioValidationError) : IllegalArgumentException(reason.name)
internal class MiniMaxVoiceIdValidationException(val reason: MiniMaxVoiceIdValidationError) : IllegalArgumentException(reason.name)

private val audioExtensions = setOf("mp3", "m4a", "wav")
private val audioMimeTypes = setOf("audio/mpeg", "audio/mp3", "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/wav", "audio/x-wav")
private val wordBreak = Regex("\\s+")

internal fun miniMaxVoiceIdValidationError(raw: String): MiniMaxVoiceIdValidationError? {
    val id = raw.trim()
    fun Char.asciiLetter() = this in 'A'..'Z' || this in 'a'..'z'
    return when {
        id.length < 8 -> MiniMaxVoiceIdValidationError.TOO_SHORT
        id.length > 256 -> MiniMaxVoiceIdValidationError.TOO_LONG
        !id.first().asciiLetter() -> MiniMaxVoiceIdValidationError.INVALID_FIRST_CHARACTER
        id.any { !it.asciiLetter() && it !in '0'..'9' && it != '-' && it != '_' } -> MiniMaxVoiceIdValidationError.INVALID_CHARACTER
        id.last() == '-' || id.last() == '_' -> MiniMaxVoiceIdValidationError.INVALID_LAST_CHARACTER
        else -> null
    }
}

internal fun isValidMiniMaxClonePromptText(raw: String): Boolean =
    raw.trimEnd().lastOrNull()?.let { it in ".!?。！？…" } ?: true

internal fun searchMiniMaxManagedVoices(query: String, voices: List<MiniMaxManagedVoice>): List<MiniMaxManagedVoice> {
    if (query.isBlank()) return voices
    val terms = query.trim().lowercase().split(wordBreak)
    return voices.filter { voice ->
        val searchable = voice.searchableText
        terms.all { it in searchable }
    }
}

internal fun shouldLoadMiniMaxManagedVoices(apiKey: String): Boolean = apiKey.isNotBlank()

internal fun mergeMiniMaxManagedVoices(
    remoteVoices: List<MiniMaxManagedVoice>,
    pendingCreatedVoices: List<MiniMaxManagedVoice>,
): List<MiniMaxManagedVoice> {
    val confirmed = remoteVoices.mapTo(HashSet()) { it.type to it.voiceId }
    return pendingCreatedVoices.filterNot { (it.type to it.voiceId) in confirmed } + remoteVoices
}

internal fun miniMaxAudioValidationError(
    metadata: MiniMaxAudioMetadata,
    purpose: MiniMaxAudioPurpose,
): MiniMaxAudioValidationError? {
    val extension = metadata.displayName?.substringAfterLast('.', "")?.lowercase()
    val mime = metadata.mimeType?.substringBefore(';')?.trim()?.lowercase()
    if (extension !in audioExtensions && mime !in audioMimeTypes) return MiniMaxAudioValidationError.UNSUPPORTED_FORMAT
    if ((metadata.sizeBytes ?: 0L) > MINIMAX_AUDIO_MAX_BYTES) return MiniMaxAudioValidationError.FILE_TOO_LARGE
    val duration = metadata.durationMs ?: return null
    return when {
        purpose == MiniMaxAudioPurpose.PROMPT_AUDIO ->
            MiniMaxAudioValidationError.PROMPT_TOO_LONG.takeIf { duration >= MINIMAX_PROMPT_AUDIO_MAX_DURATION_MS }
        duration < MINIMAX_CLONE_AUDIO_MIN_DURATION_MS -> MiniMaxAudioValidationError.CLONE_TOO_SHORT
        duration > MINIMAX_CLONE_AUDIO_MAX_DURATION_MS -> MiniMaxAudioValidationError.CLONE_TOO_LONG
        else -> null
    }
}

internal fun miniMaxVoiceManagementEndpointOrNull(rawBaseUrl: String, endpoint: String): String? {
    val address = rawBaseUrl.trim().toHttpUrlOrNull() ?: return null
    val operation = endpoint.trim().trim('/')
    if (operation.isBlank()) return null
    val path = address.encodedPath.trimEnd('/')
    val root = when {
        path.endsWith("/v1/t2a_v2", ignoreCase = true) -> path.dropLast("/v1/t2a_v2".length)
        path.endsWith("/v1", ignoreCase = true) -> path.dropLast(3)
        else -> path
    }
    val host = when (address.host) {
        "api-bj.minimaxi.com" -> "api.minimaxi.com"
        "api-uw.minimax.io" -> "api.minimax.io"
        else -> address.host
    }
    return address.newBuilder().host(host).encodedPath("$root/v1/").addPathSegments(operation).build().toString()
}

internal fun buildMiniMaxGetVoicesPayload(): String = buildJsonObject { put("voice_type", "all") }.toString()

internal fun buildMiniMaxDeleteVoicePayload(voice: MiniMaxManagedVoice): String = buildJsonObject {
    put("voice_type", voice.type.apiId)
    put("voice_id", voice.voiceId)
}.toString()

internal fun buildMiniMaxVoiceClonePayload(fileId: Long, request: MiniMaxVoiceCloneRequest, promptFileId: Long? = null): String =
    buildJsonObject {
        put("file_id", fileId)
        put("voice_id", request.voiceId.trim())
        if (promptFileId != null) putJsonObject("clone_prompt") {
            put("prompt_audio", promptFileId)
            put("prompt_text", request.promptText.trim())
        }
        if (request.textValidation.isNotBlank()) {
            put("text_validation", request.textValidation.trim())
            put("accuracy", 0.7)
        }
        put("need_noise_reduction", request.needNoiseReduction)
        put("need_volume_normalization", request.needVolumeNormalization)
        put("aigc_watermark", false)
    }.toString()

internal fun buildMiniMaxVoiceDesignPayload(request: MiniMaxVoiceDesignRequest): String = buildJsonObject {
    put("prompt", request.prompt.trim())
    put("preview_text", request.previewText.trim())
    if (request.customVoiceId.isNotBlank()) put("voice_id", request.customVoiceId.trim())
    put("aigc_watermark", false)
}.toString()

private fun JsonObject.text(field: String): String? = this[field]?.jsonPrimitive?.contentOrNull

private fun Json.voiceResponse(raw: String): JsonObject {
    val body = parseToJsonElement(raw).jsonObject
    val status = body["base_resp"]?.jsonObject ?: return body
    val code = status["status_code"]?.jsonPrimitive?.intOrNull ?: return body
    if (code != 0) throw MiniMaxApiException(code, status.text("status_msg").orEmpty())
    return body
}

internal fun decodeMiniMaxUploadedFileId(raw: String, json: Json): Long =
    json.voiceResponse(raw)["file"]?.jsonObject?.get("file_id")?.jsonPrimitive?.longOrNull
        ?: error("MiniMax upload response is missing file_id")

internal fun decodeMiniMaxManagedVoices(raw: String, json: Json): List<MiniMaxManagedVoice> {
    val body = json.voiceResponse(raw)
    return buildList {
        for (category in MiniMaxManagedVoiceType.entries) {
            for (item in body[category.apiId]?.jsonArray.orEmpty()) {
                val properties = item.jsonObject
                val id = properties.text("voice_id")?.trim().orEmpty()
                if (id.isEmpty()) continue
                val lines = properties["description"]?.jsonArray.orEmpty().mapNotNull {
                    it.jsonPrimitive.contentOrNull?.trim()?.takeIf(String::isNotEmpty)
                }
                add(MiniMaxManagedVoice(id, category, lines, properties.text("created_time").orEmpty()))
            }
        }
    }
}

internal fun decodeMiniMaxVoiceDesignResult(raw: String, json: Json, prompt: String): MiniMaxVoiceCreationResult {
    val body = json.voiceResponse(raw)
    val id = body.text("voice_id")?.trim()?.takeIf(String::isNotEmpty)
        ?: error("MiniMax voice design response is missing voice_id")
    val description = listOfNotNull(prompt.trim().takeIf(String::isNotEmpty))
    return MiniMaxVoiceCreationResult(MiniMaxManagedVoice(id, MiniMaxManagedVoiceType.GENERATION, description), body.text("trial_audio"))
}

internal fun decodeMiniMaxVoiceCloneResult(raw: String, json: Json, voiceId: String): MiniMaxVoiceCreationResult {
    val body = json.voiceResponse(raw)
    return MiniMaxVoiceCreationResult(MiniMaxManagedVoice(voiceId, MiniMaxManagedVoiceType.CLONING), body.text("demo_audio"))
}

internal fun requireMiniMaxDeleteSucceeded(raw: String, json: Json, expectedVoiceId: String) {
    val id = json.voiceResponse(raw).text("voice_id")?.trim().orEmpty()
    check(id.isEmpty() || id == expectedVoiceId) { "MiniMax deleted an unexpected voice ID" }
}
