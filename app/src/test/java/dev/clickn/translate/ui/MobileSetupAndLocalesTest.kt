package dev.clickn.translate.ui

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.*
import org.junit.Test

class MobileSetupAndLocalesTest {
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
        val placeholder = Regex("%(?:\\d+\\$)?[-+# 0,(]*\\d*(?:\\.\\d+)?[a-zA-Z%]")
        for (locale in listOf("values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN")) {
            val strings = resources(locale)
            base.forEach { (key, value) ->
                assertTrue("$locale missing $key", strings[key].orEmpty().isNotBlank())
                val expected = placeholder.findAll(value).map { it.value }.toList().sorted()
                val actual = placeholder.findAll(strings.getValue(key)).map { it.value }.toList().sorted()
                assertEquals("$locale/$key", expected, actual)
            }
        }
    }

    @Test fun localizedLabelsHaveReadableWordsAndNoEscapedHtmlArtifacts() {
        val repeatedWord = Regex("""(?iu)\b(\p{L}{2,})(?:\s+\1\b){2,}""")
        val literalEntity = Regex("""&\s*(?:#\s*\d+|quot|nbsp);""")
        val gluedScripts = Regex("""[a-zA-Z][а-яА-ЯёЁ]|[а-яА-ЯёЁ][a-zA-Z]""")
        val escapes = Regex("""\\[nt]|%(?:\d+\$)?[a-zA-Z]""")
        val malformed = mutableListOf<String>()
        for (locale in listOf("values", "values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN")) {
            for ((key, text) in resources(locale)) {
                if (literalEntity.containsMatchIn(text) || repeatedWord.containsMatchIn(text) ||
                    locale == "values-ru" && gluedScripts.containsMatchIn(text.replace(escapes, " "))) {
                    malformed += "$locale/$key"
                }
            }
        }
        assertTrue(malformed.joinToString(), malformed.isEmpty())
    }

    @Test fun translatedSetupHintsPreserveServicePathsAndModelFileNames() {
        val literals = mapOf(
            "settings_deepl_protocol_deeplx_hint" to listOf("/translate"),
            "settings_tts_http_hint" to listOf("/api/tts"),
            "err_manga_ocr_all_mirrors_failed_format" to listOf("huggingface.co"),
            "update_dialog_failed_format" to listOf("api.github.com"),
            "onboarding_cloud_provider_scnet" to listOf("SCNet"),
            "settings_paddle_help" to listOf("det.onnx", "rec.onnx", "inference.yml"),
        )
        for (locale in listOf("values", "values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN")) {
            val strings = resources(locale)
            for ((key, names) in literals) {
                for (name in names) assertTrue("$locale/$key missing $name", name in strings.getValue(key))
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
