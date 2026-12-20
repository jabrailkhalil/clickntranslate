package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ActivityScenario
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.R
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class HelpAndLanguageControlsDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun versionAppearsInsideHelpHeadingOnly() {
        val firstRun = mutableStateOf(false)
        val fromHelp = mutableStateOf(false)
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var version: String
            scenario.onActivity { host ->
                version = host.getString(R.string.settings_about_version_format, BuildConfig.VERSION_NAME)
                host.setContent { MobileSetupScreen(onFinished = {}, onAdvanced = {}, firstRun = firstRun.value, openedFromHelp = fromHelp.value) }
            }
            compose.onNodeWithText(version).assertDoesNotExist()
            compose.runOnIdle { fromHelp.value = true }
            compose.onNode(hasText(version) and hasAnyAncestor(hasTestTag("help-heading")), useUnmergedTree = true).assertIsDisplayed()
            compose.runOnIdle { firstRun.value = true }
            compose.onNodeWithText(version).assertDoesNotExist()
        }
    }

    @Test fun searchingAndPinningADisabledLanguageKeepsTheExplicitConflictAction() {
        val chosen = mutableListOf<String>()
        val blocked = mutableListOf<String>()
        val pins = mutableStateOf(emptyList<String>())
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var pin: String
            scenario.onActivity { host ->
                pin = host.getString(R.string.lang_picker_pin)
                host.setContent {
                    LanguagePicker("Pick", "de", onSelect = { chosen.add(it) }, allowAuto = false,
                        allowedLanguageCodes = setOf("DE", "RU", "EN"), disabledLanguageCodes = setOf("RU"),
                        disabledStatusLabel = "Unavailable", onDisabledSelect = { blocked.add(it) }, pinned = pins.value,
                        onTogglePin = { pins.value = listOf(it) })
                }
            }
            compose.onNodeWithText("Pick").assertIsDisplayed().performClick()
            val search = compose.onNode(hasSetTextAction())
            search.assertIsDisplayed().assertIsFocused().performTextInput("ru")
            search.assertTextContains("ru")
            compose.onNodeWithContentDescription(pin).assertIsDisplayed().performClick()
            compose.runOnIdle { assertEquals(listOf("ru"), pins.value) }
            compose.onNode(hasText("ru", ignoreCase = true) and hasClickAction() and !hasSetTextAction())
                .assertIsDisplayed().performClick()
            compose.runOnIdle {
                assertEquals(listOf("ru"), blocked)
                assertEquals(emptyList<String>(), chosen)
            }
        }
    }
}
