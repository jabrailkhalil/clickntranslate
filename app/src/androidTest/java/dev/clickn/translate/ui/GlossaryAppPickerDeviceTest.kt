package dev.clickn.translate.ui

import android.graphics.Bitmap
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextReplacement
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.appcontext.SelectableApp
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class GlossaryAppPickerDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun searchClearsAndReturnsTheRequestedAppFromALongList() {
        val items = (0..150).map { SelectableApp("reader.package.$it", "Reader $it") }
        val picked = mutableListOf<SelectableApp>()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var clear: String
            lateinit var empty: String
            scenario.onActivity { host ->
                clear = host.getString(R.string.glossary_app_picker_clear_search)
                empty = host.getString(R.string.glossary_app_picker_empty)
                host.setContent {
                    MaterialTheme(colorScheme = darkColorScheme()) {
                        GlossaryAppPickerDialog(items, false, items.last().packageName, onDismiss = {}) { picked.add(it) }
                    }
                }
            }
            val query = compose.onNode(hasSetTextAction())
            query.performTextReplacement("does-not-exist")
            compose.onNodeWithText(empty).assertIsDisplayed()
            compose.onNodeWithContentDescription(clear).performClick()
            query.performTextReplacement("reader.package.150")
            val match = compose.onNode(hasText("Reader 150") and hasClickAction())
            match.assertIsDisplayed()
            val instrumentation = InstrumentationRegistry.getInstrumentation()
            val shot = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
            try {
                File(instrumentation.targetContext.filesDir, "qa-glossary-app-picker.png").outputStream().use {
                    assertTrue(shot.compress(Bitmap.CompressFormat.PNG, 100, it))
                }
            } finally { shot.recycle() }
            match.performClick()
            compose.runOnIdle { assertEquals(listOf(items.last()), picked) }
        }
    }
}
