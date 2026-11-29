// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.overlay

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsFieldPolicy
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.data.normalizedFloatingButtonAlpha
import java.io.File
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.*
import org.junit.Test

class FloatingButtonOpacityTest {
    @Test fun safeOpacityTableAndLegacyDefault() {
        listOf(-2f to 0.1f, 0f to 0.1f, 0.1f to 0.1f, 0.42f to 0.42f,
            1f to 1f, 2f to 1f, Float.NaN to 1f, Float.POSITIVE_INFINITY to 1f,
            Float.NEGATIVE_INFINITY to 1f).forEach { (value, expected) ->
            assertEquals("$value", expected, normalizedFloatingButtonAlpha(value), 0f)
        }
        assertEquals(1f, SettingsFieldPolicy.decodePortable(JsonObject(emptyMap())).settings.floatingButtonAlpha, 0f)
    }

    @Test fun translationPresetDoesNotOverwriteGlobalButtonOpacity() {
        val preset = TranslationPresetCatalog.fromSettings(
            id = "button_alpha", name = "test", shortName = "test", settings = Settings(),
        )
        for (alpha in listOf(0.1f, 0.5f, 1f)) {
            assertEquals(alpha, preset.applyTo(Settings(floatingButtonAlpha = alpha)).floatingButtonAlpha, 0f)
        }
    }

    @Test fun windowOpacityIsIsolatedFromMenuAndExistingButtonAnimations() {
        val source = File("src/main/java/dev/clickn/translate/overlay/FloatingButtonManager.kt").readText()
        val apply = source.substringAfter("fun applyOpacity(value: Float)").substringBefore("/**")
        assertTrue(apply.contains("normalizedFloatingButtonAlpha(value)"))
        assertTrue(apply.contains("if (params.alpha == buttonAlpha) return"))
        assertTrue(apply.contains("params.alpha = buttonAlpha"))
        assertTrue(apply.contains("wm.updateViewLayout(button, params)"))
        assertFalse(apply.contains("animate()"))
        assertFalse(apply.contains("menuParams"))
        assertTrue(source.contains("alpha = buttonAlpha\n") || source.contains("alpha = buttonAlpha\r\n"))
        // Existing interaction animation stays a separate, multiplicative View alpha.
        assertTrue(source.contains("button.animate().alpha(0.75f)"))
        assertTrue(source.contains("target.alpha = 1f"))
        val service = File("src/main/java/dev/clickn/translate/service/CaptureService.kt").readText()
        val observer = service.substringAfter("private fun observeCaptureSettings(").substringBefore("private fun startOcrWarmup")
        val styled = observer.indexOf("applyOverlayConfig(s, syncFloatingWindowLock = true)")
        assertTrue("Initial opacity is applied before the button is shown", styled >= 0 && observer.indexOf("button.show()") > styled)
        assertTrue(service.contains("it.applyOpacity(settings.floatingButtonAlpha)"))
    }

    @Test fun settingsSliderUsesExistingCardAndPersistenceBoundaries() {
        val ui = File("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt").readText()
        val card = ui.substringAfter("item(key = SectionKeys.FLOATING)")
            .substringBefore("item(key = SectionKeys.ARC_MENU)")
        assertTrue(card.indexOf("value = floatingSize") < card.indexOf("value = floatingAlpha"))
        assertTrue(card.indexOf("value = floatingAlpha") < card.indexOf("settings_search_item_floating_snap"))
        assertTrue(card.contains("valueRange = 0.1f..1f"))
        assertTrue(card.contains("settings_alpha_label_format, (floatingAlpha * 100).roundToInt()"))
        assertTrue(ui.contains("floatingAlpha = normalizedFloatingButtonAlpha(s.floatingButtonAlpha)"))
        val form = ui.substringAfter("fun buildSnapshot()").substringBefore("val presetForm")
        assertTrue(form.contains("floatingButtonAlpha = floatingAlpha,"))
        val submit = ui.substringAfter("val doSave:").substringBefore("val modelDownloadBusy")
        assertTrue(submit.contains("val submittedDraft = buildSnapshot()"))
        assertTrue(submit.contains("viewModel.saveForm(submittedBaseline, submittedDraft)"))
        val immediate = ui.substringAfter("fun autoSaveFloatingButtonSettings()").substringBefore("scope.launch")
        assertTrue(immediate.contains("viewModel.saveFloatingButtonSettings("))
        assertTrue(immediate.contains("alpha = floatingAlpha,"))
        assertEquals("floating", dev.clickn.translate.ui.settingsSearchRoute(dev.clickn.translate.R.string.settings_search_item_floating_alpha)?.sectionKey)
        assertTrue("floatingButtonAlpha" in SettingsFieldPolicy.portableFieldNames)
    }
}
