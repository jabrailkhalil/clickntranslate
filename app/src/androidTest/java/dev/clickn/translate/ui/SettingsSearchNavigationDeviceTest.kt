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
import dev.clickn.translate.onboarding.OnboardingPrefs
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsSearchNavigationDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun selectingInvertFromGeneralRevealsAndScrollsToThePreviouslyCollapsedOcrControl() {
        withSettings { _, labels ->
            val general = hasText(labels.getString(R.string.refine_general)) and hasClickAction()
            compose.waitUntil(15_000) { compose.onAllNodes(general).fetchSemanticsNodes().isNotEmpty() }
            compose.onNode(general).performClick()
            compose.onNodeWithText(labels.getString(R.string.settings_section_app_lang)).assertIsDisplayed()
            openInvert(labels).assertIsDisplayed()
            compose.onNodeWithContentDescription(labels.getString(R.string.settings_search_btn)).assertIsDisplayed()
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
        try {
            if (!completed) OnboardingPrefs.markCompleted(app)
            val intent = Intent(app, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_START_ROUTE, MainActivity.ROUTE_SETTINGS)
            ActivityScenario.launch<MainActivity>(intent).use { block(app, AppLocalePrefs.uiContext(app)) }
        } finally {
            if (!completed) {
                val edit = firstRun.edit()
                if (hasFlag) edit.putBoolean("completed_v4", false) else edit.remove("completed_v4")
                edit.commit()
            }
        }
    }
}
