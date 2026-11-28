package dev.clickn.translate.tts

import java.util.Locale

data class SystemTtsVoiceOption(val name: String, val localeTag: String, val networkConnectionRequired: Boolean)

internal fun shouldLoadSystemTtsVoices(ttsEnabled: Boolean, systemProviderSelected: Boolean): Boolean =
    ttsEnabled && systemProviderSelected

private data class RankedVoice(
    val voice: SystemTtsVoiceOption,
    val languageRank: Int,
    val localeKey: String,
    val nameKey: String,
)

private val voiceOrder = compareBy<RankedVoice>({ it.languageRank }, { it.voice.networkConnectionRequired },
    { it.localeKey }, { it.nameKey })

internal fun orderedSystemTtsVoiceOptions(
    voices: Collection<SystemTtsVoiceOption>,
    preferredLanguageTag: String,
): List<SystemTtsVoiceOption> {
    val preferred = Locale.forLanguageTag(preferredLanguageTag.trim())
    val useLanguage = preferred.language.isNotEmpty() && preferred.language != "auto"
    // A system engine can expose hundreds of voices. Parse each locale and fold each sort key once.
    val ranked = voices.asSequence().filter { it.name.isNotBlank() }.map { voice ->
        val locale = Locale.forLanguageTag(voice.localeTag)
        val rank = when {
            !useLanguage -> 2
            locale == preferred -> 0
            locale.language == preferred.language -> 1
            else -> 2
        }
        RankedVoice(voice, rank, voice.localeTag.lowercase(), voice.name.lowercase())
    }
    return ranked.sortedWith(voiceOrder).distinctBy { it.nameKey }.map { it.voice }.toList()
}

internal fun selectSystemTtsVoiceForLanguage(
    voices: Collection<SystemTtsVoiceOption>,
    requested: String,
    languageTag: String,
): String? {
    val name = requested.trim()
    if (name.isEmpty()) return null
    val language = Locale.forLanguageTag(languageTag).language
    return voices.firstOrNull { voice ->
        voice.name.equals(name, ignoreCase = true) &&
            (language.isEmpty() || Locale.forLanguageTag(voice.localeTag).language == language)
    }?.name
}
