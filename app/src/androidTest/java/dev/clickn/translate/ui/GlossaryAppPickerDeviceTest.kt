package dev.clickn.translate.ui

import android.graphics.Bitmap
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextReplacement
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import kotlinx.coroutines.runBlocking
import dev.clickn.translate.appcontext.SelectableApp
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class GlossaryAppPickerDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun openingAnEmptyTermFormUsesTheSavedLanguages() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val store = app.settingsRepository
        val before = runBlocking { store.get() }
        try {
            runBlocking { store.update { it.copy(sourceLang = "ar", targetLang = "ru") } }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                lateinit var manage: String
                lateinit var add: String
                lateinit var one: String
                lateinit var batch: String
                lateinit var title: String
                lateinit var source: String
                lateinit var target: String
                scenario.onActivity { host ->
                    manage = host.getString(R.string.library_manage_count).substringBefore('%')
                    add = host.getString(R.string.glossary_add)
                    one = host.getString(R.string.glossary_add_mode_single)
                    batch = host.getString(R.string.glossary_add_mode_batch)
                    title = host.getString(R.string.glossary_add_page_title)
                    source = host.getString(R.string.glossary_source_language)
                    target = host.getString(R.string.glossary_target_language)
                    host.setContent { MaterialTheme { GlossaryScreen(onBack = {}) } }
                }
                compose.onAllNodes(hasText(manage, substring = true) and hasClickAction()).onFirst().performClick()
                compose.onNodeWithContentDescription(add).performClick()
                compose.onNode(hasContentDescription(batch) and hasClickAction()).assertIsDisplayed()
                compose.onNode(hasContentDescription(one) and hasClickAction()).assertIsDisplayed().performClick()
                compose.waitUntil(8_000) { compose.onAllNodes(hasText(title)).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(hasScrollToIndexAction()).performScrollToIndex(1)
                compose.onNode(hasText(source) and hasText("ar") and hasClickAction()).performScrollTo().assertIsDisplayed()
                compose.onNode(hasText(target) and hasText("ru") and hasClickAction()).performScrollTo().assertIsDisplayed()
            }
        } finally {
            runBlocking {
                store.update { current ->
                    if (current.sourceLang == "ar" && current.targetLang == "ru") {
                        current.copy(sourceLang = before.sourceLang, targetLang = before.targetLang)
                    } else current
                }
            }
        }
    }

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
