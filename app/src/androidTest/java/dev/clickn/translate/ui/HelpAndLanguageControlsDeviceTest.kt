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
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.UiPreferenceField
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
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

    @Test fun searchingAndPinningADisabledLanguageKeepsTheExplicitConflictAction() = withPickerLocale {
        val chosen = mutableListOf<String>()
        val blocked = mutableListOf<String>()
        val pins = mutableStateOf(emptyList<String>())
        val args = InstrumentationRegistry.getArguments()
        val output = args.getString("pickerFrames")?.let { name ->
            require(name.matches(Regex("[A-Za-z0-9_-]{1,40}")))
            val target = InstrumentationRegistry.getInstrumentation().targetContext
            File(target.filesDir, "qa-language-picker/$name").apply { check(isDirectory || mkdirs()) }
        }
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var pin: String
            lateinit var unpin: String
            lateinit var conflict: String
            lateinit var label: String
            lateinit var language: String
            scenario.onActivity { host ->
                val theme = if (args.getString("journeyTheme") == "dark") ThemeMode.DARK else ThemeMode.LIGHT
                pin = host.getString(R.string.lang_picker_pin)
                unpin = host.getString(R.string.lang_picker_unpin)
                conflict = host.getString(R.string.lang_picker_already_target)
                label = host.getString(R.string.onboarding_source_label)
                language = Languages.nameOf(host, "ru")
                host.setContent {
                    host.MainWindowTheme(theme) {
                        LanguagePicker(label, "de", onSelect = { chosen.add(it) }, allowAuto = false,
                            allowedLanguageCodes = setOf("DE", "RU", "EN"), disabledLanguageCodes = setOf("RU"),
                            disabledStatusLabel = conflict, onDisabledSelect = { blocked.add(it) }, pinned = pins.value,
                            onTogglePin = { code -> pins.value = if (code in pins.value) emptyList() else listOf(code) })
                    }
                }
            }
            compose.onNodeWithText(label).assertIsDisplayed().performClick()
            val search = compose.onNode(hasSetTextAction())
            search.assertIsDisplayed().assertIsFocused().performTextInput("ru")
            search.assertTextContains("ru")
            compose.onNodeWithText(conflict, useUnmergedTree = true).assertIsDisplayed()
            if (output != null) captureUiFixture(compose, output, "00-ready")
            compose.onNodeWithText(language, useUnmergedTree = true).assertIsDisplayed()
                .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val results = mutableListOf<TextLayoutResult>()
                    assertTrue(read(results))
                    val layout = results.single()
                    assertEquals("Keep the short language name intact", 1, layout.lineCount)
                    assertFalse("Do not truncate the language", layout.hasVisualOverflow)
                    assertEquals(language.length, layout.getLineEnd(0, visibleEnd = true))
                }
            compose.onNodeWithContentDescription(pin).assertIsDisplayed().performClick()
            compose.runOnIdle { assertEquals(listOf("ru"), pins.value) }
            val removePin = compose.onNodeWithContentDescription(unpin).assertIsDisplayed()
            if (output != null) captureUiFixture(compose, output, "01-pinned")
            removePin.performClick()
            compose.runOnIdle { assertEquals(emptyList<String>(), pins.value) }
            compose.onNodeWithContentDescription(pin).assertIsDisplayed()
            search.assertTextContains("ru")
            if (output != null) captureUiFixture(compose, output, "02-unpinned")
            compose.onNode(hasText("ru", ignoreCase = true) and hasClickAction() and !hasSetTextAction())
                .assertIsDisplayed().performClick()
            compose.runOnIdle {
                assertEquals(listOf("ru"), blocked)
                assertEquals(emptyList<String>(), chosen)
            }
        }
    }

    // The modal sheet has a separate window. Launch the activity in the requested locale
    // so the field and the sheet use the same resources.
    private fun withPickerLocale(test: () -> Unit) {
        val language = InstrumentationRegistry.getArguments().getString("journeyLocale") ?: return test()
        require(language in setOf("en", "ru", "de", "es", "fr", "zh-CN"))
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val field = UiPreferenceField.LANGUAGE
        val prefs = field.prefs(target)
        val initial = prefs.all
        val locale = Locale.getDefault()
        try {
            AppLocalePrefs.write(target, language)
            test()
        } finally {
            Locale.setDefault(locale)
            val edit = prefs.edit().remove(field.key).remove(field.revisionKey)
            (initial[field.key] as? String)?.let { edit.putString(field.key, it) }
            (initial[field.revisionKey] as? Long)?.let { edit.putLong(field.revisionKey, it) }
            check(edit.commit())
        }
    }
}
