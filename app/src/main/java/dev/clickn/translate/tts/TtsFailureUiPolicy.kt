package dev.clickn.translate.tts

import android.content.Context
import dev.clickn.translate.R
import dev.clickn.translate.data.Languages
import java.util.Collections
import java.util.IdentityHashMap

internal sealed interface TtsFailureUiReason {
    data class LanguageUnavailable(val languageTag: String) : TtsFailureUiReason
    data class MiniMaxApi(val statusCode: Int, val statusMessage: String) : TtsFailureUiReason
    data class Generic(val detail: String) : TtsFailureUiReason
}

internal fun shortSpeechFailureDetail(raw: String): String {
    val result = StringBuilder(160)
    var space = false
    for (c in raw) {
        if (c.isWhitespace()) { space = result.isNotEmpty(); continue }
        if (space) result.append(' ')
        result.append(c)
        space = false
        if (result.length > 160) {
            result.setLength(159)
            if (result.last().isHighSurrogate()) result.setLength(158)
            return result.append('…').toString()
        }
    }
    return result.toString()
}

internal fun ttsFailureUiReason(error: Throwable): TtsFailureUiReason {
    val seen = Collections.newSetFromMap(IdentityHashMap<Throwable, Boolean>())
    var cause: Throwable? = error
    var providerFailure: MiniMaxApiException? = null
    var firstMessage: String? = null
    while (cause != null && seen.add(cause)) {
        if (cause is SystemTtsLanguageUnavailableException) return TtsFailureUiReason.LanguageUnavailable(cause.languageTag)
        if (providerFailure == null && cause is MiniMaxApiException) providerFailure = cause
        if (firstMessage == null) firstMessage = cause.message?.takeIf { it.isNotBlank() }
        cause = cause.cause
    }
    if (providerFailure != null) return TtsFailureUiReason.MiniMaxApi(providerFailure.statusCode, providerFailure.statusMessage)
    val description = firstMessage ?: error.javaClass.simpleName.ifBlank { "Unknown error" }
    return TtsFailureUiReason.Generic(shortSpeechFailureDetail(description))
}

internal fun Context.ttsFailureMessage(error: Throwable): String {
    val detail = when (val reason = ttsFailureUiReason(error)) {
        is TtsFailureUiReason.LanguageUnavailable -> return getString(R.string.toast_tts_language_unavailable_format,
            Languages.nameOf(this, reason.languageTag))
        is TtsFailureUiReason.MiniMaxApi -> miniMaxApiErrorMessage(reason.statusCode, reason.statusMessage)
        is TtsFailureUiReason.Generic -> reason.detail
    }
    return getString(R.string.toast_tts_failed_format, detail)
}
