package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.os.Build
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.text.TextLayoutResult
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.UiPreferenceField
import java.io.File
import java.util.Locale
import java.util.concurrent.CopyOnWriteArrayList
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CompactLanguagePickerDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun targetNameAndSwapActionStayReadableAlongsideThePinButton() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("narrowPicker") == "true")
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val config = app.resources.configuration
        assertTrue("Use the disposable 320dp AVD at 130% font scale", Build.HARDWARE in setOf("ranchu", "goldfish") &&
            config.screenWidthDp in 300..340 && config.fontScale in 1.29f..1.31f)
        val previous = AppLocalePrefs.read(app)
        val oldLocale = Locale.getDefault()
        try {
            // ModalBottomSheet owns a separate Android window. Give its host the real app locale.
            AppLocalePrefs.write(app, "ru")
            verifyPicker()
        } finally {
            AppLocalePrefs.write(app, previous)
            // The test runner may kill this process immediately. Wait for the
            // preceding apply instead of leaving later tests in the picker locale.
            assertTrue(UiPreferenceField.LANGUAGE.prefs(app).edit().commit())
            Locale.setDefault(oldLocale)
        }
    }

    private fun verifyPicker() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext
        val localized = AppLocalePrefs.live(app)
        val status = localized.getString(R.string.lang_picker_already_target)
        val title = localized.getString(R.string.lang_en)
        val taps = CopyOnWriteArrayList<String>()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    MaterialTheme {
                        LanguagePickerSheet(
                            currentCode = "ru", pinned = emptyList(), allowAuto = false,
                            allowedLanguageCodes = setOf("en"), disabledLanguageCodes = setOf("en"),
                            disabledStatusLabel = status, onDisabledSelect = { taps += "swap:$it" },
                            onSelect = { taps += "select:$it" }, onTogglePin = { taps += "pin:$it" }, onDismiss = {},
                        )
                    }
                }
            }
            val name = compose.onNodeWithText(title, useUnmergedTree = true)
            val detail = compose.onNodeWithText(status, useUnmergedTree = true)
            compose.waitUntil(8_000) { name.isDisplayed() && detail.isDisplayed() }
            name.assertIsDisplayed()
            detail.assertIsDisplayed()
            // The accessibility tree can precede the dialog's first composited frame.
            compose.waitForIdle()
            instrumentation.uiAutomation.waitForIdle(300, 6_000)
            val shot = requireNotNull(instrumentation.uiAutomation.takeScreenshot())
            try {
                File(app.filesDir, "qa-picker-compact.png").outputStream().use {
                    assertTrue(shot.compress(Bitmap.CompressFormat.PNG, 100, it))
                }
            } finally { shot.recycle() }
            for ((node, label) in listOf(name to title, detail to status)) {
                node.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val results = mutableListOf<TextLayoutResult>()
                    assertTrue(read(results))
                    val layout = results.single()
                    val description = "$label: box=" + layout.size + ", paragraph=" + layout.multiParagraph.width +
                        "x" + layout.multiParagraph.height + ", last glyph=" + layout.getBoundingBox(label.lastIndex)
                    instrumentation.addResults(Bundle().apply { putString("layout-$label", description) })
                    assertEquals(description, 1, layout.lineCount)
                    assertEquals(description, label.length, layout.getLineEnd(0, visibleEnd = true))
                    assertFalse(description, layout.isLineEllipsized(0))
                    // Font scaling can round a line box by a fraction of a pixel. Check all
                    // glyph bounds against the actual integer size, including the final letter.
                    label.indices.forEach { index ->
                        val glyph = layout.getBoundingBox(index)
                        assertTrue(description, glyph.left >= -1f && glyph.right <= layout.size.width + 1f)
                        assertTrue(description, glyph.top >= -1f && glyph.bottom <= layout.size.height + 1f)
                    }
                }
            }
            compose.onNodeWithContentDescription(localized.getString(R.string.lang_picker_pin)).performClick()
            compose.runOnIdle { assertEquals(listOf("pin:en"), taps) }
            compose.onNodeWithText(title).performClick()
            compose.waitUntil(5_000) { taps.size == 2 }
            compose.runOnIdle { assertEquals(listOf("pin:en", "swap:en"), taps) }
        }
    }
}
