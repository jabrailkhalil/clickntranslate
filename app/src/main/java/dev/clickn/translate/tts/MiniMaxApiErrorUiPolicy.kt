package dev.clickn.translate.tts

import android.content.Context
import dev.clickn.translate.R

internal fun Context.miniMaxApiErrorMessage(error: MiniMaxApiException): String =
    miniMaxApiErrorMessage(error.statusCode, error.statusMessage)

internal fun Context.miniMaxApiErrorMessage(statusCode: Int, statusMessage: String): String {
    miniMaxApiErrorReason(statusCode)?.let { return getString(it.messageRes) }
    val detail = shortSpeechFailureDetail(statusMessage)
    return if (detail.isEmpty()) getString(R.string.settings_tts_minimax_error_unknown, statusCode)
    else getString(R.string.settings_tts_minimax_error_unknown_detail, statusCode, detail)
}
