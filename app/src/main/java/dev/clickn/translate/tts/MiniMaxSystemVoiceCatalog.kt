package dev.clickn.translate.tts

import java.text.Normalizer
import java.util.Locale

data class MiniMaxSystemVoice(val language: String, val voiceId: String, val name: String) {
    internal val searchableText = voiceSearchKey(listOf(language, name, voiceId).joinToString(" "))
}

private fun voiceSearchKey(value: String) = Normalizer.normalize(value, Normalizer.Form.NFKC).lowercase(Locale.ROOT)
private val wordBreak = Regex("[\\s\\p{Z}]+")
internal const val MINIMAX_SYSTEM_VOICE_SOURCE_URL = "https://platform.minimaxi.com/docs/faq/system-voice-id"

internal val MINIMAX_SYSTEM_VOICES: List<MiniMaxSystemVoice> by lazy {
    val input = requireNotNull(MiniMaxSystemVoice::class.java.getResourceAsStream("/catalog/minimax-system-voices.tsv")) {
        "The built-in speech directory is missing"
    }
    input.bufferedReader(Charsets.UTF_8).useLines { rows ->
        rows.filter { it.isNotEmpty() }.map { row ->
            val idStart = row.indexOf('\t') + 1
            val idEnd = row.indexOf('\t', idStart)
            require(idStart > 1 && idEnd > idStart)
            MiniMaxSystemVoice(row.substring(0, idStart - 1), row.substring(idStart, idEnd), row.substring(idEnd + 1))
        }.toList()
    }
}

internal fun searchMiniMaxSystemVoices(query: String, voices: List<MiniMaxSystemVoice> = MINIMAX_SYSTEM_VOICES): List<MiniMaxSystemVoice> {
    val search = voiceSearchKey(query).trim()
    if (search.isEmpty()) return voices
    val words = search.split(wordBreak)
    return voices.filter { candidate -> words.all { it in candidate.searchableText } }
}
