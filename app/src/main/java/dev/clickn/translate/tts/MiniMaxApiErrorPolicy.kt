package dev.clickn.translate.tts

import androidx.annotation.StringRes
import dev.clickn.translate.R
import java.util.Collections
import java.util.IdentityHashMap

internal enum class MiniMaxApiErrorReason(@StringRes val messageRes: Int, vararg codes: Int) {
    RETRY_LATER(R.string.settings_tts_minimax_error_retry_later, 1000, 1024, 1033),
    REQUEST_TIMEOUT(R.string.settings_tts_minimax_error_request_timeout, 1001),
    RATE_LIMIT(R.string.settings_tts_minimax_error_rate_limit, 1002),
    INVALID_API_KEY(R.string.settings_tts_minimax_error_api_key, 1004, 2049),
    INSUFFICIENT_BALANCE(R.string.settings_tts_minimax_error_balance, 1008),
    INPUT_SENSITIVE(R.string.settings_tts_minimax_error_input_sensitive, 1026),
    OUTPUT_SENSITIVE(R.string.settings_tts_minimax_error_output_sensitive, 1027),
    TOKEN_LIMIT(R.string.settings_tts_minimax_error_token_limit, 1039),
    CONNECTION_LIMIT(R.string.settings_tts_minimax_error_connection_limit, 1041),
    INVALID_CHARACTERS(R.string.settings_tts_minimax_error_invalid_characters, 1042),
    ASR_SIMILARITY_MISMATCH(R.string.settings_tts_minimax_error_asr_similarity, 1043),
    PROMPT_SIMILARITY_MISMATCH(R.string.settings_tts_minimax_error_prompt_similarity, 1044),
    INVALID_PARAMETERS(R.string.settings_tts_minimax_error_parameters, 2013),
    INVALID_CLONE_SAMPLE_OR_VOICE_ID(R.string.settings_tts_minimax_error_clone_sample_or_voice_id, 20132),
    INVALID_VOICE_DURATION(R.string.settings_tts_minimax_error_voice_duration, 2037),
    VOICE_CLONING_DISABLED(R.string.settings_tts_minimax_error_cloning_disabled, 2038),
    DUPLICATE_VOICE_ID(R.string.settings_tts_minimax_error_duplicate_voice_id, 2039),
    VOICE_ID_ACCESS_DENIED(R.string.settings_tts_minimax_error_voice_id_access, 2042),
    BURST_RATE_LIMIT(R.string.settings_tts_minimax_error_burst_rate, 2045),
    PROMPT_AUDIO_TOO_LONG(R.string.settings_tts_minimax_prompt_audio_too_long, 2048),
    PLAN_RESOURCE_LIMIT(R.string.settings_tts_minimax_error_plan_limit, 2056);

    private val statusCodes = codes

    companion object {
        internal val byCode = buildMap<Int, MiniMaxApiErrorReason> {
            for (reason in MiniMaxApiErrorReason.entries) for (code in reason.statusCodes) put(code, reason)
        }
    }
}

internal fun miniMaxApiErrorReason(statusCode: Int): MiniMaxApiErrorReason? = MiniMaxApiErrorReason.byCode[statusCode]

private val spacing = Regex("\\s+")
private fun cleanStatusMessage(raw: String) = raw.trim().replace(spacing, " ").take(200)

internal class MiniMaxApiException(val statusCode: Int, statusMessage: String) : RuntimeException() {
    val statusMessage: String = cleanStatusMessage(statusMessage)
    override val message: String
        get() = if (statusMessage.isEmpty()) "MiniMax API error $statusCode" else "MiniMax API error $statusCode: $statusMessage"
}

internal fun Throwable.miniMaxApiExceptionOrNull(): MiniMaxApiException? {
    val visited = Collections.newSetFromMap(IdentityHashMap<Throwable, Boolean>())
    var error: Throwable? = this
    while (error != null && visited.add(error)) {
        if (error is MiniMaxApiException) return error
        error = error.cause
    }
    return null
}
