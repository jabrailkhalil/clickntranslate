package dev.clickn.translate.ui

import dev.clickn.translate.R
import dev.clickn.translate.data.OverlayPlacement
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationOutputDirection
import dev.clickn.translate.data.TranslationOutputLayout
import dev.clickn.translate.data.TranslatorEngine
import org.junit.Assert.*
import org.junit.Test

class SettingsSearchCatalogTest {
    @Test fun currentValuesUseLabelsAndDoNotIncludePrivateConfiguration() {
        val settings = Settings(
            sourceLang = "ja", targetLang = "ru", overlayPlacement = OverlayPlacement.ABOVE,
            translationOutputFollowRecognition = true,
            translationOutputLayout = TranslationOutputLayout.VERTICAL,
            translationOutputDirection = TranslationOutputDirection.RIGHT_TO_LEFT,
            deeplApiKey = "private-example-token", localLlmMirrorUrl = "https://private.example",
        )
        fun label(id: Int) = "label-$id"
        fun values(form: Settings) = form.searchSelections(::label) { "language-$it" }
        val current = values(settings)
        assertEquals(11, current.size)
        assertTrue(settingsSearchItemLabelResIds().containsAll(current.keys))
        assertTrue(current.values.all { it.label.startsWith("label-") || it.label.startsWith("language-") })
        assertTrue(current.values.none { "private" in it.code || "private" in it.label })
        assertEquals("language-ja", current.getValue(R.string.settings_search_item_source_lang).label)
        assertEquals("language-ru", current.getValue(R.string.settings_search_item_target_lang).label)
        assertEquals(label(R.string.settings_placement_above_chip), current.getValue(R.string.settings_search_item_placement).label)
        val layout = R.string.settings_translation_output_layout_label
        assertEquals(label(R.string.settings_translation_output_follow), current.getValue(layout).label)
        val manual = values(settings.copy(translationOutputFollowRecognition = false))
        assertEquals(label(R.string.settings_translation_output_vertical) + " (" +
            label(R.string.settings_translation_output_rtl) + ")", manual.getValue(layout).label)
    }

    @Test fun localizedValueAndTechnicalCodeHaveTheSameSearchPriority() {
        val fields = SettingsSearchFields("Движок", "Распознавание", emptyList(), emptyList())
        fun score(text: String) = fields.scoreFolded(requireNotNull(SettingsSearchQuery.parse(text)),
            "автоматически", "ml kit auto")
        assertEquals(700, score("Автоматически"))
        assertEquals(700, score("ML_KIT_AUTO"))
        assertEquals(650, score("ml kit"))
        assertEquals(100, score("движок auto"))
        assertNull(score("справочник"))
    }

    @Test fun everySearchRowHasOneStableRouteAndVisibleSection() {
        val items = settingsSearchCatalogEntries()
        assertEquals(112, items.size)
        val bySection = items.groupingBy { it.sectionKey }.eachCount()
        assertEquals(mapOf("general" to 2, "presets" to 2, "translate" to 33, "tts" to 4,
            "ocr" to 23, "overlay" to 18, "capture_region" to 8, "trigger" to 5,
            "floating" to 5, "input_translation" to 1, "arc_menu" to 1, "network" to 3,
            "developer" to 2, "word_select" to 5), bySection)
        for (row in items) {
            assertSame(row, settingsSearchRoute(row.itemLabelRes))
            assertTrue(row.targetId in SETTINGS_SEARCH_TARGET_RES_IDS)
            assertEquals("res:" + row.itemLabelRes, row.entryId)
            assertNotNull(settingsSectionIndex(row.sectionKey))
        }
        assertNull(settingsSearchRoute(-1))
    }

    @Test fun collapsedPanelsProviderChoicesAndInputTranslationKeepTheirOwnDestinations() {
        val labels = listOf(R.string.settings_search_item_upscale, R.string.settings_search_item_invert,
            R.string.settings_search_item_binarize)
        assertEquals(setOf(SettingsSearchArea.PREPROCESS), labels.map { settingsSearchRoute(it)!!.area }.toSet())
        assertEquals("input_translation", settingsSearchRoute(R.string.settings_search_item_input_translation)!!.sectionKey)
        assertEquals(TranslatorEngine.ANTHROPIC, settingsSearchRoute(R.string.settings_search_item_anthropic_api_key)!!.requiredTranslatorEngine)
        assertTrue(R.string.settings_search_item_custom_theme in OVERLAY_RENDERING_SEARCH_TARGET_RES_IDS)
        assertFalse(R.string.settings_search_item_render_mode in OVERLAY_RENDERING_SEARCH_TARGET_RES_IDS)
        assertFalse(R.string.settings_search_item_orientation_model in SETTINGS_SEARCH_TARGET_RES_IDS)
    }
}
