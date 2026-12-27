package dev.clickn.translate.ui

import dev.clickn.translate.R
import dev.clickn.translate.data.PaddleModelVersion
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class MobileSetupAndLocalesTest {
    private val translatedFolders = listOf("values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN", "values-ar")

    @Test fun initialInterfaceLanguageSetsTargetWithoutReplacingAnEditedPair() {
        val automatic = dev.clickn.translate.data.Settings(sourceLang = "auto", targetLang = "en")
        for ((tag, target) in listOf("en" to "en", "ru" to "ru", "de" to "de", "fr" to "fr", "es" to "es", "zh-CN" to "zh-CN", "ar" to "ar")) {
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

    @Test fun arabicIsSelectableAndAllCountsHaveArabicPluralForms() {
        assertTrue("ar" to "العربية" in interfaceLanguages)
        val root = File("src/main/res")
        val xml = DocumentBuilderFactory.newInstance().newDocumentBuilder()
        val locales = xml.parse(root.resolve("xml/locales_config.xml")).getElementsByTagName("locale")
        val tags = (0 until locales.length).map { locales.item(it).attributes.getNamedItem("android:name").nodeValue }
        assertEquals(interfaceLanguages.map { it.first }.toSet(), tags.toSet())
        fun counts(dir: String) = root.resolve(dir).listFiles().orEmpty().filter { it.extension == "xml" }.flatMap { file ->
            val groups = xml.parse(file).getElementsByTagName("plurals")
            (0 until groups.length).map { groups.item(it) as org.w3c.dom.Element }
        }.associate { group ->
            val items = group.getElementsByTagName("item")
            group.getAttribute("name") to (0 until items.length).map {
                val item = items.item(it) as org.w3c.dom.Element
                assertTrue(item.textContent.isNotBlank())
                item.getAttribute("quantity")
            }.toSet()
        }
        val arabic = counts("values-ar")
        assertEquals(counts("values").keys, arabic.keys)
        for ((key, forms) in arabic)
            assertEquals(key, setOf("zero", "one", "two", "few", "many", "other"), forms)
    }

    @Test fun arabicDirectionIsExplicitForLocalizedNamesAndLatinCodes() {
        val strings = resources("values-ar")
        val locale = java.util.Locale.forLanguageTag("ar-EG")
        for ((source, target) in listOf(
            strings.getValue("lang_en") to strings.getValue("lang_ar"),
            strings.getValue("lang_ar") to strings.getValue("lang_en"),
            "JA" to "ZH-CN", "EN" to strings.getValue("lang_ar")
        )) {
            val direction = "من $source إلى $target"
            for (key in listOf("gallery_confirm_language", "mlkit_model_pair", "language_quick_updated_format",
                    "settings_mlkit_download_pair", "onboarding_mlkit_body", "mlkit_missing_models_dialog_message")) {
                val text = strings.getValue(key).format(locale, source, target, "ML Kit")
                assertTrue("$key — $text", direction in text)
            }
            for (key in listOf("preset_quick_summary_format", "gallery_task_settings_summary")) {
                val text = strings.getValue(key).format(locale, "OCR", "Google", source, target, "TTS")
                assertTrue("$key — $text", direction in text.split("\\n")[2])
            }
        }
        // The small preset card relies on one line per setting.
        assertEquals(4, strings.getValue("preset_quick_summary_format").split("\\n").size)
    }

    @Test fun arabicTestMessagesSeparateModelNameLatencyAndUnits() {
        val strings = resources("values-ar")
        val locale = java.util.Locale.ROOT
        for (key in listOf("settings_test_ok_openai_chat_format", "settings_test_ok_anthropic_message_format")) {
            val text = strings.getValue(key).format(locale, "example-model-4", 120)
            assertTrue(text, "example-model-4 " in text && " 120 " in text)
        }
        val count = strings.getValue("settings_test_ok_anthropic_models_format").format(locale, 4)
        assertTrue(count, "Anthropic " in count && " 4" in count)
        assertTrue(strings.getValue("settings_tts_pitch_format").format(locale, 1.25f).endsWith("1.25×"))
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

    @Test fun allInterfaceLanguagesHaveEveryTranslatedStringAndMatchingFormatArguments() {
        val base = resources("values")
        val dimension = Regex("""\b(?:dp|sp|px)\b""")
        val placeholder = Regex("%(?:\\d+\\$)?[-+# 0,(]*\\d*(?:\\.\\d+)?[a-zA-Z%]|\\{[A-Za-z_][A-Za-z0-9_]*\\}")
        for (locale in translatedFolders) {
            val strings = resources(locale)
            base.forEach { (key, value) ->
                assertTrue("$locale missing $key", strings[key].orEmpty().isNotBlank())
                // The language picker must remain usable after accidentally switching languages.
                if (key in listOf("settings_app_lang_en", "settings_app_lang_ru", "settings_app_lang_de",
                        "settings_app_lang_fr", "settings_app_lang_es", "settings_app_lang_zh", "settings_app_lang_ar")) {
                    assertEquals("$locale/$key", value, strings[key])
                }
                if (key.endsWith("_format") || key == "llm_status_ready") {
                    dimension.find(value)?.let { unit ->
                        assertEquals("$locale/$key", unit.value, dimension.find(strings.getValue(key))?.value)
                    }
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

    @Test fun localizedLabelsHaveReadableWordsAndNoEscapedHtmlArtifacts() {
        val repeatedWord = Regex("""(?iu)\b(\p{L}{2,})(?:\s+\1\b){2,}""")
        val literalEntity = Regex("""&\s*(?:#\s*\d+|quot|nbsp);""")
        val gluedScripts = Regex("""[a-zA-Z][а-яА-ЯёЁ]|[а-яА-ЯёЁ][a-zA-Z]""")
        val escapes = Regex("""\\[nt]|%(?:\d+\$)?[a-zA-Z]""")
        val malformed = mutableListOf<String>()
        for (locale in listOf("values", "values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN", "values-ar")) {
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
        for (locale in listOf("values", "values-ru", "values-de", "values-fr", "values-es", "values-zh-rCN", "values-ar")) {
            val strings = resources(locale)
            for ((key, names) in literals) {
                for (name in names) assertTrue("$locale/$key missing $name", name in strings.getValue(key))
            }
        }
    }

    @Test fun omittingImageDetailStillExplainsTheScreenshotSetting() {
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            val option = strings.getValue("settings_image_detail_omit")
            assertTrue(locale, strings.getValue("settings_image_detail_hint").contains(option))
            assertEquals(locale, strings.getValue("settings_send_screen_image"),
                strings.getValue("settings_search_item_send_screen_image"))
            assertNotEquals(locale, option, strings.getValue("settings_image_detail_auto"))
        }
    }

    @Test fun captureLogDistinguishesLoopStatesAndKeepsEngineNamesInBrackets() {
        val engineTag = Regex("""\[%\d+[$]s]""")
        val base = resources("values")
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            assertFalse("$locale loop states", strings.getValue("log_msg_loop_off") == strings.getValue("log_msg_loop_on"))
            for ((key, text) in base) {
                if (!key.startsWith("log_msg_")) continue
                val tag = engineTag.find(text)?.value ?: continue
                assertTrue("$locale/$key missing $tag", strings.getValue(key).contains(tag))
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

    private val names by lazy {
        R.string::class.java.fields.filter { it.type == Int::class.javaPrimitiveType }
            .associate { it.getInt(null) to it.name }
    }

    @Test fun paddleLanguageListsKeepDistinctNamesAndMatchTheSelectedModel() {
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            fun languages(version: PaddleModelVersion): Set<String> {
                val title = strings.getValue(names.getValue(version.displayNameRes))
                val family = if (version.name.startsWith("V6_")) "PP-OCRv6" else "PP-OCRv5"
                assertTrue("$locale $version missing $family", family in title)
                val value = strings.getValue(names.getValue(version.supportedLanguagesRes))
                val labels = value.split(',', '、', '，').map { it.trim().lowercase() }
                assertEquals("$locale $version", version.languageCount, labels.size)
                assertFalse("$locale $version has an empty name", labels.any { it.isBlank() })
                return labels.toSet().also { assertEquals("$locale $version has repeated names", labels.size, it.size) }
            }
            val lists = PaddleModelVersion.entries.associateWith(::languages)
            val tiny = lists.getValue(PaddleModelVersion.V6_TINY)
            val full = lists.getValue(PaddleModelVersion.V6_SMALL)
            assertEquals(locale, full, lists.getValue(PaddleModelVersion.V6_MEDIUM))
            assertEquals(locale, full, tiny + lists.getValue(PaddleModelVersion.V5_MOBILE))
        }
    }

    @Test fun localizedSearchFindsEveryLabelAndTheNamedIntegrations() {
        val catalog = settingsSearchCatalogEntries()
        val integrations = mapOf(
            "Umi-OCR" to R.string.settings_search_item_umi_ocr,
            "LunaTranslator" to R.string.settings_search_item_luna_ocr,
            "DeepL Pro" to R.string.settings_search_item_deepl_pro,
            "PaddleOCR" to R.string.settings_search_item_paddle_download,
            "AI Studio" to R.string.settings_search_item_paddle_ai_studio,
            "ML Kit" to R.string.settings_search_item_google_mlkit,
            "Youdao OCR" to R.string.settings_search_item_youdao_ocr,
        )
        val failures = mutableListOf<String>()
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            fun label(id: Int) = strings.getValue(names.getValue(id)).replace("\\'", "'")
            val index = LocalizedSettingsSearch(catalog, ::label)
            fun checkResult(query: String, expected: Int) {
                if (index.results(query, emptyMap()).none { it.itemLabelRes == expected }) {
                    failures += "$locale: $query → ${names[expected]}"
                }
            }
            for (row in catalog) checkResult(label(row.itemLabelRes), row.itemLabelRes)
            for ((query, expected) in integrations) checkResult(query, expected)
        }
        assertTrue("Missing settings search results: $failures", failures.isEmpty())
    }

    @Test fun customServerAndVoiceHintsPreserveTheProtocolLiterals() {
        val required = mapOf(
            "settings_baidu_lang_label" to listOf("language_type"),
            "settings_tencent_lang_label" to listOf("LanguageType"),
            "update_dialog_failed_format" to listOf("api.github.com"),
            "err_umi_ocr_no_url" to listOf("Umi-OCR"),
            "err_luna_ocr_no_url" to listOf("LunaTranslator OCR"),
            "err_openai_no_choices" to listOf("choices.message.content"),
            "err_deepl_no_translation" to listOf("translations.text"),
            "sakura_fallback_dialog_message_configured" to listOf("OpenAI"),
            "sakura_fallback_dialog_message_missing" to listOf("OpenAI"),
            "settings_dbnet_prob_desc" to listOf("DBNet", "thresh"),
            "settings_dbnet_score_desc" to listOf("box_thresh"),
            "settings_dbnet_unclip_desc" to listOf("unclip_ratio"),
            "settings_volc_tip" to listOf("cn-north-1", "TextList"),
            "settings_niutrans_flash" to listOf("Flash"),
            "settings_niutrans_pro" to listOf("Pro"),
            "settings_tts_http_hint" to listOf("JSON", "/api/tts"),
            "settings_tts_volcengine_hint" to listOf("HTTP", "AK", "SK"),
            "settings_tts_volcengine_preset_resource" to listOf("seed-tts-2.0"),
            "settings_tts_volcengine_clone_resource" to listOf("seed-icl-2.0"),
            "settings_tts_emotion_placeholder" to listOf("neutral", "happy", "sad", "angry"),
            "settings_tts_http_base_url_placeholder" to listOf("http://192.168.0.2:2333", "https://tts.example.com"),
            "settings_tts_http_token_placeholder" to listOf("Authorization"),
            "settings_tts_mimo_style_help" to listOf("role=user", "role=assistant"),
            "llm_mirror_hf_official" to listOf("huggingface.co"),
            "llm_mirror_hf_mirror" to listOf("hf-mirror.com"),
            "settings_anthropic_compatibility_hint" to listOf("/v1/messages", "x-api-key", "Anthropic Messages"),
            "settings_ocr_chip_umi" to listOf("Umi-OCR"),
            "settings_ocr_chip_luna" to listOf("LunaTranslator"),
            "settings_umi_ocr_url_hint" to listOf("Umi-OCR", "HTTP", "PNG"),
            "settings_luna_ocr_url_hint" to listOf("LunaTranslator", "PNG", "image"),
            "settings_ocr_chip_paddle_ai_studio" to listOf("PP-OCRv6"),
            "settings_paddle_ai_studio_description" to listOf("PP-OCRv6", "PaddleOCR", "AI Studio"),
            "settings_tencent_id_label" to listOf("SecretId"),
            "settings_tencent_key_label" to listOf("SecretKey"),
            "settings_search_item_umi_ocr" to listOf("Umi-OCR", "HTTP"),
            "settings_search_item_luna_ocr" to listOf("LunaTranslator", "HTTP"),
            "settings_search_item_paddle_ai_studio" to listOf("PP-OCRv6", "AI Studio"),
            "settings_search_item_paddle_download" to listOf("PaddleOCR"),
            "settings_search_item_deepl_pro" to listOf("DeepL Pro"),
            "settings_search_item_youdao_ocr" to listOf("AppKey", "Secret"),
            "settings_search_item_youdao_pictrans" to listOf("AppKey", "Secret"),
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
        val examples = listOf(
            "settings_api_key_placeholder", "settings_model_placeholder", "settings_anthropic_base_url_placeholder",
            "settings_anthropic_api_key_placeholder", "settings_anthropic_model_placeholder",
            "settings_umi_ocr_url_placeholder", "settings_luna_ocr_url_placeholder",
        )
        val defaults = resources("values")
        for (locale in translatedFolders + "values") {
            val strings = resources(locale)
            for (key in examples) assertEquals("$locale/$key", defaults.getValue(key), strings.getValue(key))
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

    @Test fun localizedDictionaryExamplesRemainValidJsonWithIdenticalFieldNamesAndTypes() {
        fun structure(value: JsonElement): JsonElement = when (value) {
            is JsonObject -> JsonObject(value.mapValues { structure(it.value) })
            is JsonArray -> JsonArray(value.map(::structure))
            is JsonPrimitive -> if (value.isString) JsonPrimitive("") else value
        }
        fun example(locale: String): JsonElement {
            val text = resources(locale).getValue("default_dictionary_prompt")
                .replace("\\n", "\n").replace("\\\"", "\"")
            val start = text.indexOf("\n{") + 1
            val end = text.lastIndexOf("\n}") + 2
            assertTrue("$locale dictionary example", start > 0 && end > start)
            return structure(Json.parseToJsonElement(text.substring(start, end)))
        }
        val expected = example("values")
        for (locale in translatedFolders) assertEquals(locale, expected, example(locale))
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
