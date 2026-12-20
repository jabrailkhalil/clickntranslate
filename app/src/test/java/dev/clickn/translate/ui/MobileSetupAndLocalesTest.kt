package dev.clickn.translate.ui

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.*
import org.junit.Test

class MobileSetupAndLocalesTest {
    private val translatedFolders = listOf("values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN")

    @Test fun initialInterfaceLanguageSetsTargetWithoutReplacingAnEditedPair() {
        val automatic = dev.clickn.translate.data.Settings(sourceLang = "auto", targetLang = "en")
        for ((tag, target) in listOf("en" to "en", "ru" to "ru", "de" to "de", "fr" to "fr", "es" to "es", "zh-CN" to "zh-CN")) {
            val locale = java.util.Locale.forLanguageTag(tag)
            assertEquals(target, setupInterfaceLanguageSettings(automatic, locale, true, false, "en").targetLang)
            assertEquals(automatic, setupInterfaceLanguageSettings(automatic, locale, false, false, "en"))
            assertEquals(automatic, setupInterfaceLanguageSettings(automatic, locale, true, true, "en"))
            val existing = automatic.copy(targetLang = "ja")
            assertEquals(existing, setupInterfaceLanguageSettings(existing, locale, true, false, "en"))
            val explicit = automatic.copy(sourceLang = "de")
            assertEquals(explicit, setupInterfaceLanguageSettings(explicit, locale, true, false, "en"))
        }
        assertEquals("fr", setupInterfaceLanguageSettings(automatic.copy(targetLang = "ru"),
            java.util.Locale.FRENCH, true, false, "ru").targetLang)
    }

    @Test fun guidedLanguageSelectionRequiresASourceForServicesWithoutDetection() {
        for (engine in listOf(dev.clickn.translate.data.TranslatorEngine.MYMEMORY, dev.clickn.translate.data.TranslatorEngine.GOOGLE_ML_KIT)) {
            assertFalse(setupLanguagePairReady(dev.clickn.translate.data.Settings(translatorEngine = engine)))
            assertTrue(setupLanguagePairReady(dev.clickn.translate.data.Settings(translatorEngine = engine, sourceLang = "en")))
        }
        assertTrue(setupLanguagePairReady(dev.clickn.translate.data.Settings(translatorEngine = dev.clickn.translate.data.TranslatorEngine.GOOGLE)))
        assertFalse(setupLanguagePairReady(null))
    }

    @Test fun guidedSettingsLinksResolveToExistingSections() {
        for ((section, index) in listOf("ocr" to 4, "translate" to 2, "floating" to 10))
            assertEquals(section, index, settingsSectionIndex(section))
    }

    @Test fun allSixInterfaceLanguagesHaveEveryTranslatedStringAndMatchingFormatArguments() {
        val base = resources("values")
        val placeholder = Regex("%(?:\\d+\\$)?[-+# 0,(]*\\d*(?:\\.\\d+)?[a-zA-Z%]|\\{[A-Za-z_][A-Za-z0-9_]*\\}")
        for (locale in translatedFolders) {
            val strings = resources(locale)
            base.forEach { (key, value) ->
                assertTrue("$locale missing $key", strings[key].orEmpty().isNotBlank())
                // The language picker must remain usable after accidentally switching languages.
                if (key in listOf("settings_app_lang_en", "settings_app_lang_ru", "settings_app_lang_de",
                        "settings_app_lang_fr", "settings_app_lang_es", "settings_app_lang_zh")) {
                    assertEquals("$locale/$key", value, strings[key])
                }
                if (key.endsWith("_format") || key == "llm_status_ready") {
                    for (unit in listOf("KB", "MB")) {
                        if (!value.contains(unit)) continue
                        val localUnit = when (locale) {
                            "values-ru" -> if (unit == "KB") "КБ" else "МБ"
                            "values-fr" -> if (unit == "KB") "ko" else "Mo"
                            else -> unit
                        }
                        val text = strings.getValue(key)
                        assertTrue("$locale/$key lost $unit", text.contains(unit) || text.contains(localUnit))
                    }
                }
                val expected = placeholder.findAll(value).map { it.value }.toList().sorted()
                val actual = placeholder.findAll(strings.getValue(key)).map { it.value }.toList().sorted()
                assertEquals("$locale/$key", expected, actual)
            }
        }
    }

    @Test fun localizedLabelsDoNotRepeatTheSameWordIndefinitely() {
        val repeatedWord = Regex("""\b([\p{L}]{2,})(?:\s+\1){3,}\b""", RegexOption.IGNORE_CASE)
        for (locale in translatedFolders + "values") {
            for ((key, text) in resources(locale)) {
                assertFalse("$locale/$key repeats the same word", repeatedWord.containsMatchIn(text))
            }
        }
    }

    @Test fun interfaceTextDoesNotDisplayUnresolvedHtmlEntities() {
        val entity = Regex("""&\s*(?:#\s*\d+|amp|nbsp|lt|gt|quot|apos)\s*;""")
        val invalid = (translatedFolders + "values").flatMap { locale ->
            resources(locale).filterValues(entity::containsMatchIn).keys.map { "$locale/$it" }
        }
        assertTrue("Unexpected HTML entities in $invalid", invalid.isEmpty())
    }

    @Test fun customServerAndVoiceHintsPreserveTheProtocolLiterals() {
        val required = mapOf(
            "settings_thinking_format_openai_chat" to listOf("OpenAI Chat Completions"),
            "settings_thinking_format_openai_responses" to listOf("OpenAI Responses"),
            "settings_thinking_custom_json_hint" to listOf("JSON", "{effort}", "model", "messages", "stream"),
            "settings_llm_encode_text_unicode_hint" to listOf("UTF-16", "\\\\uXXXX", "Base64"),
            "settings_openai_top_p" to listOf("top_p"),
            "settings_openai_top_p_format" to listOf("top_p"),
            "settings_openai_request_options_reset_confirm_message" to listOf("top_p", "max_tokens"),
            "settings_translation_preset_missing_paddle_format" to listOf("PP-OCR"),
            "settings_deepl_protocol_deeplx" to listOf("DeepLX"),
            "settings_deepl_protocol_deeplx_hint" to listOf("/translate", "DeepLX"),
            "settings_deepl_bearer_hint" to listOf("Bearer", "DeepL-Auth-Key"),
            "settings_tts_minimax_hint" to listOf("MiniMax", "voice_id", "t2a_v2"),
        )
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            for ((key, literals) in required) {
                val value = strings.getValue(key)
                for (literal in literals) {
                    val token = Regex("(?<![A-Za-z0-9_])" + Regex.escape(literal) + "(?![A-Za-z0-9_])",
                        if (literal == "DeepLX") setOf(RegexOption.IGNORE_CASE) else emptySet())
                    assertTrue("$locale/$key lost $literal", token.containsMatchIn(value))
                }
            }
        }
    }

    private fun resources(directory: String): Map<String, String> = buildMap {
        val folder = File("src/main/res/$directory")
        for (file in folder.listFiles().orEmpty().filter { it.extension == "xml" }) {
            val nodes = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).getElementsByTagName("string")
            for (index in 0 until nodes.length) {
                val node = nodes.item(index)
                if (node.attributes.getNamedItem("translatable")?.nodeValue == "false") continue
                val name = node.attributes.getNamedItem("name").nodeValue
                assertFalse("duplicate $directory/$name", containsKey(name))
                put(name, node.textContent)
            }
        }
    }
}
