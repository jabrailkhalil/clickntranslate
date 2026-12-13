package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.R
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class HelpAndLanguageControlsDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun largeSetupAndEngineTitlesFitAtNarrowWidths() {
        val title = mutableStateOf("Настроим переводчик")
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, 1.65f)) {
                        Box(Modifier.width(320.dp)) { SetupTitleBar(title.value, onBack = {}) }
                    }
                }
            }
            for (text in listOf(title.value, "Sprachen und Übersetzungsdienste", "Langues et moteurs")) {
                compose.runOnIdle { title.value = text }
                val node = compose.onNodeWithText(text, useUnmergedTree = true).assertIsDisplayed()
                val height = node.fetchSemanticsNode().boundsInRoot.height
                node.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val results = mutableListOf<TextLayoutResult>()
                    assertTrue(read(results))
                    val layout = results.single()
                    assertTrue(text, !layout.didOverflowHeight && layout.size.height <= height + 1)
                }
            }
        }
    }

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
            compose.onNodeWithText("Pick").performClick()
            compose.onNode(hasSetTextAction()).performTextInput("ru")
            compose.onNodeWithContentDescription(pin).performClick()
            compose.runOnIdle { assertEquals(listOf("ru"), pins.value) }
            compose.onNode(hasText("ru", ignoreCase = true) and hasClickAction() and !hasSetTextAction()).performClick()
            compose.runOnIdle {
                assertEquals(listOf("ru"), blocked)
                assertEquals(emptyList<String>(), chosen)
            }
        }
    }
}
