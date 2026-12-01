package dev.clickn.translate.ui

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.ThemeModePrefs
import dev.clickn.translate.ui.theme.ThemeMode
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = ClickTranslateApp::class, qualifiers = "en-rUS")
@LooperMode(LooperMode.Mode.PAUSED)
class LocaleRuntimeTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()
    @Test fun russianChoiceAppliesToStartupImmediately() {
        compose.onNodeWithTag("setup-options").performScrollToNode(hasTestTag("setup-language-ru"))
        compose.onNodeWithTag("setup-language-ru").performScrollTo().assertIsDisplayed().performClick()
        compose.waitForIdle()
        assertSetupShown("Язык интерфейса")
        compose.onNodeWithTag("setup-language-ru").assertIsSelected()
        assertEquals("ru", AppLocalePrefs.read(compose.activity))
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        assertSetupShown("Язык интерфейса")
        compose.onNodeWithTag("setup-language-ru").assertIsSelected()
    }
    @Test fun allSixInterfaceLanguagesApplyInActualActivity() {
        val choices = listOf(
            "Русский" to "Язык интерфейса",
            "Deutsch" to "App-Sprache",
            "Français" to "Langue de l’interface",
            "Español" to "Idioma de la interfaz",
            "中文" to "界面语言",
            "English" to "Interface language",
        )
        choices.forEach { (name, heading) ->
            compose.onNodeWithTag("setup-options").performScrollToNode(hasText(name))
            compose.onNodeWithText(name).performScrollTo().assertIsDisplayed().performClick()
            compose.waitForIdle()
            assertEquals("Selected language must immediately update actual resources", heading, resource(R.string.mobile_interface_language))
            assertSetupShown(heading)
        }
    }
    @Test fun paperThemePersistsAcrossRecreation() {
        compose.onNodeWithText(resource(R.string.setup_next)).performClick()
        compose.waitForIdle()
        compose.onNodeWithTag("setup-options").performScrollToNode(hasTestTag("theme-${ThemeMode.PAPER_NIGHT}"))
        compose.onNodeWithTag("theme-${ThemeMode.PAPER_NIGHT}").assertIsDisplayed().assertHasClickAction()
        compose.onNodeWithTag("theme-${ThemeMode.PAPER_NIGHT}").performClick()
        compose.waitForIdle()
        assertEquals(ThemeMode.PAPER_NIGHT, ThemeModePrefs.read(compose.activity))
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        assertEquals(ThemeMode.PAPER_NIGHT, ThemeModePrefs.read(compose.activity))
        val controller = androidx.core.view.WindowCompat.getInsetsController(compose.activity.window, compose.activity.window.decorView)
        assertFalse(controller.isAppearanceLightStatusBars)
    }
    @Test fun characterChoiceCanScrollSelectAndSurviveRecreation() {
        finishIntro()
        compose.onNodeWithText(resource(R.string.mobile_nav_settings)).performClick()
        listClick(resource(R.string.refine_floating))
        // Includes the last row: all companions must be reachable on a small screen.
        listOf("momo", "doc", "chester").forEach { id ->
            compose.onNodeWithTag("floating-appearance").performScrollToNode(hasTestTag("companion-$id"))
            compose.onNodeWithTag("companion-$id").assertIsDisplayed().performClick()
            compose.waitForIdle()
            assertEquals(id, dev.clickn.translate.data.CompanionPrefs.read(compose.activity))
        }
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        assertEquals("chester", dev.clickn.translate.data.CompanionPrefs.read(compose.activity))
    }

    private fun finishIntro() {
        repeat(MobileSetupSteps.COUNT - 1) {
            compose.onNodeWithText(resource(R.string.setup_next)).performClick()
            compose.waitForIdle()
        }
        compose.waitUntil(10_000) {
            compose.onAllNodes(hasTestTag("setup-next") and isEnabled()).fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText(resource(R.string.setup_finish)).assertIsDisplayed().assertIsEnabled().performClick()
        // Finish awaits capture-mode initialization on IO; Compose idleness alone is not its completion receipt.
        compose.waitUntil(10_000) {
            compose.onAllNodes(hasText(resource(R.string.mobile_nav_settings)) and hasClickAction())
                .fetchSemanticsNodes().size == 1
        }
        compose.onNodeWithText(resource(R.string.mobile_nav_settings)).assertIsDisplayed()
    }

    @Test fun heroDefaultIsExplicitlyConfirmedAndStepSurvivesRecreation() {
        val prefs = dev.clickn.translate.data.CompanionPrefs
        assertFalse(prefs.hasSelection(compose.activity))
        repeat(2) { compose.onNodeWithTag("setup-next").performClick(); compose.waitForIdle() }
        compose.onNodeWithText(resource(R.string.setup_hero_title)).assertIsDisplayed()
        compose.onNodeWithTag("companion-chester").performScrollTo().assertIsSelected()
        assertFalse(prefs.hasSelection(compose.activity))
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        compose.onNodeWithTag("setup-options").performScrollToIndex(0)
        compose.onNodeWithText(compose.activity.getString(R.string.setup_step, 3, 4)).assertIsDisplayed()
        compose.onNodeWithTag("setup-next").performClick()
        assertTrue(prefs.hasSelection(compose.activity))
        assertEquals("chester", prefs.read(compose.activity))
        compose.onNodeWithText(resource(R.string.engine_preferences)).assertIsDisplayed()
    }

    @Test fun setupKeepsSavedCustomWithoutAPictureUntilAnotherCharacterIsExplicitlyChosen() {
        val prefs = dev.clickn.translate.data.CompanionPrefs
        compose.runOnIdle { prefs.write(compose.activity, prefs.CUSTOM) }
        repeat(2) { compose.onNodeWithTag("setup-next").performClick(); compose.waitForIdle() }
        compose.onNodeWithTag("setup-options").performScrollToNode(hasTestTag("companion-custom"))
        compose.onNodeWithTag("companion-custom").assertIsSelected()
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        compose.onNodeWithTag("setup-options").performScrollToNode(hasTestTag("companion-custom"))
        compose.onNodeWithTag("companion-custom").assertIsSelected()
        compose.onNodeWithTag("setup-next").performClick()
        assertEquals(prefs.CUSTOM, prefs.read(compose.activity))
        compose.onNodeWithContentDescription(resource(R.string.setup_previous)).performClick()
        compose.onNodeWithTag("setup-options").performScrollToNode(hasTestTag("companion-doc"))
        compose.onNodeWithTag("companion-doc").performScrollTo().performClick()
        assertEquals("doc", prefs.read(compose.activity))
    }
    private fun assertSetupShown(label: String) {
        compose.onNodeWithTag("setup-options").performScrollToIndex(0)
        compose.waitForIdle()
        compose.onNodeWithTag("setup-options").performScrollToNode(hasText(label))
        compose.onNodeWithText(label).assertIsDisplayed()
    }
    private fun listClick(label: String) {
        val row = hasText(label) and hasClickAction()
        compose.onNode(hasScrollAction()).performScrollToNode(row)
        compose.onNode(row).performClick()
    }
    private fun resource(id: Int) = compose.activity.getString(id)
    private fun openAdvanced() {
        compose.runOnIdle { AppLocalePrefs.write(compose.activity, "en") }
        compose.waitForIdle()
        finishIntro()
        compose.onNodeWithText(resource(R.string.mobile_nav_settings)).performClick()
        compose.waitUntil(10_000) { compose.onAllNodes(hasScrollAction()).fetchSemanticsNodes().isNotEmpty() }
        listClick(resource(R.string.mobile_advanced))
    }
    @Test fun displayModeChoiceSavesTheActualSetting() {
        val repo = (compose.activity.application as ClickTranslateApp).settingsRepository
        kotlinx.coroutines.runBlocking { repo.update { it.copy(renderMode = dev.clickn.translate.data.RenderMode.BLOCKS) } }
        openAdvanced()
        listClick(resource(R.string.refine_overlay))
        compose.onNodeWithText(resource(R.string.settings_render_floating_window_chip)).performScrollTo().performClick()
        compose.onNodeWithText(resource(R.string.settings_save_btn), useUnmergedTree = true).performClick()
        compose.waitUntil(10_000) { kotlinx.coroutines.runBlocking { repo.get().renderMode == dev.clickn.translate.data.RenderMode.FLOATING_WINDOW } }
    }
    @Test fun languageRecreationPreservesUnsavedSettingsDraft() {
        val repo = (compose.activity.application as ClickTranslateApp).settingsRepository
        kotlinx.coroutines.runBlocking { repo.update { it.copy(renderMode = dev.clickn.translate.data.RenderMode.BLOCKS) } }
        openAdvanced()
        listClick(resource(R.string.refine_overlay))
        compose.onNodeWithText(resource(R.string.settings_render_floating_window_chip)).performScrollTo().performClick()
        compose.onNodeWithText(resource(R.string.settings_render_floating_window_chip)).assertIsSelected()
        assertEquals(dev.clickn.translate.data.RenderMode.BLOCKS, kotlinx.coroutines.runBlocking { repo.get().renderMode })
        compose.onNodeWithContentDescription(resource(R.string.common_back)).performClick()
        listClick(resource(R.string.refine_general))
        compose.onNodeWithText(resource(R.string.settings_app_lang_en)).performClick()
        val previousActivity = compose.activity
        compose.onNodeWithText(resource(R.string.settings_app_lang_ru)).performClick()
        compose.waitUntil(10_000) {
            compose.activity !== previousActivity && compose.activity.resources.configuration.locales[0].language == "ru"
        }
        compose.waitForIdle()
        compose.onNodeWithContentDescription(resource(R.string.common_back)).performClick()
        listClick(resource(R.string.refine_overlay))
        compose.onNodeWithText(resource(R.string.settings_render_floating_window_chip)).performScrollTo().assertIsSelected()
        assertEquals(dev.clickn.translate.data.RenderMode.BLOCKS, kotlinx.coroutines.runBlocking { repo.get().renderMode })
        compose.onNodeWithText(resource(R.string.settings_save_btn), useUnmergedTree = true).performClick()
        compose.waitUntil(10_000) { kotlinx.coroutines.runBlocking { repo.get().renderMode == dev.clickn.translate.data.RenderMode.FLOATING_WINDOW } }
    }

}
