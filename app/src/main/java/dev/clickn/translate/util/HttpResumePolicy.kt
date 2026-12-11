package dev.clickn.translate.util

import java.net.HttpURLConnection

data class HttpResumePlan(val append: Boolean, val initialDownloaded: Long, val expectedTotal: Long)

object HttpResumePolicy {
    fun rangeHeader(existingBytes: Long): String? = if (existingBytes > 0) "bytes=$existingBytes-" else null

    fun unsatisfiedTotal(contentRange: String?): Long? {
        val value = contentRange?.trim() ?: return null
        if (!value.startsWith("bytes */", ignoreCase = true)) return null
        return decimal(value, 8, value.length)
    }

    fun checkedResponsePlan(
        existingBytes: Long,
        responseCode: Int,
        contentLength: Long,
        contentRange: String?,
    ): HttpResumePlan? {
        if (responseCode == HttpURLConnection.HTTP_OK) return HttpResumePlan(false, 0L, contentLength)
        if (responseCode != HttpURLConnection.HTTP_PARTIAL) return null
        val value = contentRange?.trim() ?: return null
        if (!value.startsWith("bytes ", ignoreCase = true)) return null
        val dash = value.indexOf('-', 6)
        val slash = value.indexOf('/', dash + 1)
        val start = decimal(value, 6, dash) ?: return null
        val end = decimal(value, dash + 1, slash) ?: return null
        if (start != existingBytes || end < start || end - start == Long.MAX_VALUE) return null
        if (contentLength >= 0 && end - start + 1 != contentLength) return null
        val unknown = value.length == slash + 2 && value[slash + 1] == '*'
        val total = if (unknown) -1L else decimal(value, slash + 1, value.length)?.takeIf { it > end } ?: return null
        return HttpResumePlan(start > 0, start, total)
    }

    fun responsePlan(existingBytes: Long, responseCode: Int, contentLength: Long): HttpResumePlan {
        if (responseCode != HttpURLConnection.HTTP_PARTIAL || existingBytes <= 0) {
            return HttpResumePlan(false, 0L, contentLength)
        }
        val total = if (contentLength in 0..Long.MAX_VALUE - existingBytes) existingBytes + contentLength else -1L
        return HttpResumePlan(true, existingBytes, total)
    }

    /** Parse an HTTP decimal field directly in the header, rejecting signs and values outside Long. */
    private fun decimal(text: String, from: Int, end: Int): Long? {
        if (from < 0 || from >= end || end > text.length) return null
        var value = 0L
        for (i in from until end) {
            val digit = text[i] - '0'
            if (digit !in 0..9 || value > (Long.MAX_VALUE - digit) / 10) return null
            value = value * 10 + digit
        }
        return value
    }
}
