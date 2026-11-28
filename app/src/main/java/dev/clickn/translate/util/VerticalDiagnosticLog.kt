package dev.clickn.translate.util

import timber.log.Timber

internal object VerticalDiagnosticLog {
    const val TAG = "VerticalDiag"

    fun i(message: String) {
        val parts = chunks(message)
        for ((index, text) in parts.withIndex()) {
            val logger = Timber.tag(TAG)
            if (parts.size > 1) logger.i("[%d/%d] %s", index + 1, parts.size, text) else logger.i("%s", text)
        }
    }

    fun w(t: Throwable, message: String) = warn(message, t)

    fun w(message: String) = warn(message, null)

    private fun warn(message: String, error: Throwable?) {
        for ((index, text) in chunks(message).withIndex()) {
            if (index == 0 && error != null) Timber.tag(TAG).w(error, "%s", text)
            else Timber.tag(TAG).w("%s", text)
        }
    }

    fun text(value: String?): String {
        if (value == null) return ""
        if ('\n' !in value && '\r' !in value) return value
        return buildString(value.length) {
            for (c in value) when (c) {
                '\r' -> append("\\r")
                '\n' -> append("\\n")
                else -> append(c)
            }
        }
    }

    internal fun chunks(message: String, maxChunkChars: Int = 3000): List<String> {
        require(maxChunkChars > 0) { "maxChunkChars must be positive" }
        return if (message.length <= maxChunkChars) listOf(message) else message.chunked(maxChunkChars)
    }
}
