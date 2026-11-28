package dev.clickn.translate.data

import java.util.Locale
import okhttp3.HttpUrl

internal enum class CleartextHostIssueKind { SCHEME, PATH_OR_PARAMETERS, PORT, INVALID_HOST }

internal data class CleartextHostIssue(val lineNumber: Int, val value: String, val kind: CleartextHostIssueKind)

internal data class CleartextHostValidation(val hosts: List<String>, val issues: List<CleartextHostIssue>) {
    val isValid get() = issues.isEmpty()
    val firstIssue get() = issues.firstOrNull()
}

internal object CleartextHostPolicy {
    private val scheme = Regex("^[A-Za-z][A-Za-z0-9+.\\-]*://")

    fun validateMultiline(text: String) = parse(text.lineSequence())
    fun normalize(hosts: Iterable<String>): List<String> = parse(hosts.asSequence()).hosts

    private fun parse(lines: Sequence<String>): CleartextHostValidation {
        val hosts = LinkedHashMap<String, String>()
        val issues = ArrayList<CleartextHostIssue>()
        for ((index, line) in lines.withIndex()) {
            val entry = line.trim()
            if (entry.isEmpty()) continue
            val issue = when {
                scheme.containsMatchIn(entry) -> CleartextHostIssueKind.SCHEME
                entry.any { it in "/\\?#" } -> CleartextHostIssueKind.PATH_OR_PARAMETERS
                entry.startsWith('[') && "]:" in entry -> CleartextHostIssueKind.PORT
                entry.count { it == ':' } == 1 -> CleartextHostIssueKind.PORT
                else -> null
            }
            val host = if (issue == null) hostOnly(entry) else null
            if (host == null) issues.add(CleartextHostIssue(index + 1, entry, issue ?: CleartextHostIssueKind.INVALID_HOST))
            else hosts.putIfAbsent(host.lowercase(Locale.ROOT), host)
        }
        return CleartextHostValidation(hosts.values.toList(), issues)
    }

    private fun hostOnly(entry: String): String? {
        val value = entry.removeSurrounding("[", "]")
        if (value.isEmpty() || value.any { it.isWhitespace() || it in "*@%[]" }) return null
        if (value.count { it == '.' } == 3 && value.all { it == '.' || it in '0'..'9' }) {
            if (value.split('.').any { it.toIntOrNull() !in 0..255 }) return null
        }
        val canonical = try {
            HttpUrl.Builder().scheme("http").host(value).build().host
        } catch (_: IllegalArgumentException) {
            return null
        }
        return if (':' in value || value.any { it.code > 127 }) canonical else value
    }
}
