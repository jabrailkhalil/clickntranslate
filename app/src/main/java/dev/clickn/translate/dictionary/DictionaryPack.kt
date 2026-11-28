package dev.clickn.translate.dictionary

import dev.clickn.translate.data.TranslatorEngine
import java.text.Normalizer
import java.util.Locale

enum class DictionaryPackId(val wireId: String) {
    ECDICT("ecdict"), JMDICT("jmdict"), KOREAN_BASIC("korean-basic");

    val fileName: String get() = wireId + ".db"
}

data class DictionaryPackSpec(
    val id: DictionaryPackId,
    val languageCode: String,
    val displayName: String,
    val sourceName: String,
    val licenseName: String,
)

object DictionaryPackCatalog {
    val all = listOf(
        DictionaryPackSpec(DictionaryPackId.ECDICT, "en", "English (ECDICT)", "ECDICT", "MIT"),
        DictionaryPackSpec(DictionaryPackId.JMDICT, "ja", "日本語 JMdict", "Electronic Dictionary Research and Development Group", "CC BY-SA 4.0"),
        DictionaryPackSpec(DictionaryPackId.KOREAN_BASIC, "ko", "한국어 한국어기초사전", "National Institute of Korean Language", "CC BY-SA 2.0 KR（文字数据）"),
    )
    private val languages = all.associateBy { it.languageCode }
    private val packs = all.associateBy { it.id }

    fun forLanguage(languageCode: String): DictionaryPackSpec? =
        languages[languageCode.trim().substringBefore('-').lowercase(Locale.ROOT)]

    fun byId(id: DictionaryPackId): DictionaryPackSpec = packs.getValue(id)
}

fun supportsOnlineDictionaryLookup(engine: TranslatorEngine): Boolean = when (engine) {
    TranslatorEngine.OPENAI, TranslatorEngine.ANTHROPIC -> true
    else -> false
}

internal fun normalizeDictionaryHeadword(value: String): String =
    Normalizer.normalize(value.trim(), Normalizer.Form.NFKC).lowercase(Locale.ROOT)
