package dev.clickn.translate.ui

import android.content.Context
import android.content.Intent
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Languages
import dev.clickn.translate.onboarding.OnboardingPrefs
import java.io.File
import java.util.Locale
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsSearchNavigationDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    private fun capture(name: String) {
        val args = InstrumentationRegistry.getArguments()
        val run = args.getString("searchRun") ?: return
        val locale = requireNotNull(args.getString("searchLocale"))
        require(run.matches(Regex("[A-Za-z0-9_-]{1,40}")))
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val directory = File(target.filesDir, "qa-settings-search/$run/$locale")
        check(directory.isDirectory || directory.mkdirs())
        captureUiFixture(compose, directory, name)
    }

    @Test fun providerLookupFindsLocalizedLabelsByProductName() {
        withSettings { _, labels ->
            val search = hasContentDescription(labels.getString(R.string.settings_search_btn))
            compose.waitUntil(15_000) { compose.onAllNodes(search).fetchSemanticsNodes().isNotEmpty() }
            compose.onNode(search).performClick()
            val input = compose.onNode(hasSetTextAction() and isFocused())
            val queries = listOf(
                "Umi-OCR" to R.string.settings_search_item_umi_ocr,
                "LunaTranslator" to R.string.settings_search_item_luna_ocr,
                "AI Studio" to R.string.settings_search_item_paddle_ai_studio,
                "DeepL Pro" to R.string.settings_search_item_deepl_pro,
            )
            for ((query, resource) in queries) {
                input.performTextReplacement(query)
                val result = hasText(labels.getString(resource)) and hasClickAction() and !hasSetTextAction()
                compose.waitUntil(8_000) { compose.onAllNodes(result).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(result).assertIsDisplayed()
                capture("provider-" + query.replace(' ', '-'))
            }
        }
    }

    @Test fun searchDisplaysTheLocalizedSelectionAndStillAcceptsEngineCodes() {
        withSettings { app, labels ->
            val settings = runBlocking { app.settingsRepository.get() }
            val search = hasContentDescription(labels.getString(R.string.settings_search_btn))
            compose.waitUntil(15_000) { compose.onAllNodes(search).fetchSemanticsNodes().isNotEmpty() }
            compose.onNode(search).performClick()
            val input = compose.onNode(hasSetTextAction() and isFocused())
            fun checkSelection(id: Int, expected: String, query: String = labels.getString(id)) {
                input.performTextReplacement(query)
                val result = hasText(labels.getString(id)) and hasClickAction() and !hasSetTextAction()
                compose.waitUntil(8_000) { compose.onAllNodes(result).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(result).assertIsDisplayed().assertTextContains(expected, substring = true)
            }
            checkSelection(R.string.settings_search_item_ocr_switch,
                labels.getString(ocrEngineLabelRes(settings.ocrEngine)), settings.ocrEngine.name)
            capture("selected-engine")
            checkSelection(R.string.settings_search_item_source_lang, Languages.nameOf(labels, settings.sourceLang))
            checkSelection(R.string.settings_search_item_target_lang, Languages.nameOf(labels, settings.targetLang))
            if (settings.translationOutputFollowRecognition) {
                checkSelection(R.string.settings_translation_output_layout_label,
                    labels.getString(R.string.settings_translation_output_follow))
            }
            capture("selected-layout")
        }
    }

    @Test fun selectingInvertFromGeneralRevealsAndScrollsToThePreviouslyCollapsedOcrControl() {
        withSettings { _, labels ->
            val general = hasText(labels.getString(R.string.refine_general)) and hasClickAction()
            compose.waitUntil(15_000) { compose.onAllNodes(general).fetchSemanticsNodes().isNotEmpty() }
            compose.onNode(general).performClick()
            compose.onNodeWithText(labels.getString(R.string.settings_section_app_lang)).assertIsDisplayed()
            openInvert(labels).assertIsDisplayed()
            compose.onNodeWithContentDescription(labels.getString(R.string.settings_search_btn)).assertIsDisplayed()
            capture("invert")
        }
    }

    @Test fun activeFormExposesOneNamedSaveActionAndCommitsTheChangedSetting() {
        withSettings { app, labels ->
            val repository = app.settingsRepository
            val original = runBlocking { repository.get().preprocess.invert }
            try {
                val control = openInvert(labels)
                val saveLabel = labels.getString(R.string.settings_save_btn)
                val accessibleSave = SemanticsMatcher.expectValue(SemanticsProperties.ContentDescription, listOf(saveLabel)) and hasClickAction()
                compose.onAllNodes(accessibleSave).assertCountEquals(0)
                control.performClick()
                compose.onAllNodes(accessibleSave).assertCountEquals(1)
                capture("save")
                compose.onNode(accessibleSave).assertIsDisplayed().performClick()
                runBlocking {
                    withTimeout(10_000) { repository.settings.first { it.preprocess.invert != original } }
                }
                compose.waitUntil(10_000) { compose.onAllNodes(accessibleSave).fetchSemanticsNodes().isEmpty() }
            } finally {
                runBlocking { repository.update { it.copy(preprocess = it.preprocess.copy(invert = original)) } }
            }
        }
    }

    private fun openInvert(labels: Context): SemanticsNodeInteraction {
        val search = hasContentDescription(labels.getString(R.string.settings_search_btn))
        val searchResult = labels.getString(R.string.settings_search_item_invert)
        val control = compose.onNodeWithText(labels.getString(R.string.settings_preprocess_invert))
        compose.waitUntil(15_000) { compose.onAllNodes(search).fetchSemanticsNodes().isNotEmpty() }
        compose.onNode(search).performClick()
        compose.onNode(hasSetTextAction() and isFocused()).performTextInput(searchResult)
        compose.onNode(hasText(searchResult) and hasClickAction() and !hasSetTextAction()).performClick()
        compose.waitUntil(10_000) { runCatching { control.assertIsDisplayed() }.isSuccess }
        return control
    }

    private fun withSettings(block: (ClickTranslateApp, Context) -> Unit) {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val firstRun = app.getSharedPreferences("onboarding", Context.MODE_PRIVATE)
        val hasFlag = firstRun.contains("completed_v4")
        val completed = OnboardingPrefs.isCompleted(app)
        val locale = InstrumentationRegistry.getArguments().getString("searchLocale")
        val previous = AppLocalePrefs.read(app)
        val previousDefault = Locale.getDefault()
        try {
            if (locale != null) {
                require(locale in setOf("en", "ru", "de", "es", "fr", "zh-CN"))
                AppLocalePrefs.write(app, locale)
            }
            if (!completed) OnboardingPrefs.markCompleted(app)
            val intent = Intent(app, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_START_ROUTE, MainActivity.ROUTE_SETTINGS)
            ActivityScenario.launch<MainActivity>(intent).use {
                try {
                    block(app, AppLocalePrefs.uiContext(app))
                } catch (failure: Throwable) {
                    runCatching { capture("failure") }
                    throw failure
                }
            }
        } finally {
            if (locale != null) {
                AppLocalePrefs.write(app, previous)
                Locale.setDefault(previousDefault)
            }
            if (!completed) {
                val edit = firstRun.edit()
                if (hasFlag) edit.putBoolean("completed_v4", false) else edit.remove("completed_v4")
                edit.commit()
            }
        }
    }
}
