package dev.clickn.translate.ui

import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.view.WindowCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.ThemeModePrefs
import dev.clickn.translate.data.UiPreferenceField
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class MainWindowThemeDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun changingTheAppThemeUpdatesBothSystemBarsWithoutRelaunching() {
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val field = UiPreferenceField.THEME
        val preferences = field.prefs(target)
        val initial = preferences.all
        val output = InstrumentationRegistry.getArguments().getString("barFrames")?.let { name ->
            require(name.matches(Regex("[A-Za-z0-9_-]{1,40}")))
            File(target.filesDir, "qa-system-bars/$name").apply { check(isDirectory || mkdirs()) }
        }
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                compose.waitForIdle()
                fun verify(mode: Int, lightBackground: Boolean) {
                    ThemeModePrefs.write(target, mode)
                    compose.waitForIdle()
                    scenario.onActivity { activity ->
                        val window = activity.window
                        val bars = WindowCompat.getInsetsController(window, window.decorView)
                        assertEquals("Status bar in theme $mode", lightBackground, bars.isAppearanceLightStatusBars)
                        assertEquals("Navigation bar in theme $mode", lightBackground, bars.isAppearanceLightNavigationBars)
                    }
                    if (output != null) captureUiFixture(compose, output, "theme-$mode")
                }
                verify(ThemeMode.DARK, false)
                verify(ThemeMode.LIGHT, true)
                verify(ThemeMode.AMOLED, false)
                verify(ThemeMode.PAPER_DAY, true)
                verify(ThemeMode.PAPER_NIGHT, false)
                verify(ThemeMode.LIGHT, true)
                verify(ThemeMode.PAPER_NORD, false)
            }
        } finally {
            // Restore absence as well as a saved choice and its settings-import revision.
            val edit = preferences.edit().remove(field.key).remove(field.revisionKey)
            (initial[field.key] as? Int)?.let { edit.putInt(field.key, it) }
            (initial[field.revisionKey] as? Long)?.let { edit.putLong(field.revisionKey, it) }
            check(edit.commit())
        }
    }
}
