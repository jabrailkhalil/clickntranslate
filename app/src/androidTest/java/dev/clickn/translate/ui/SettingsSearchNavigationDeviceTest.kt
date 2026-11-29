package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.R
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsSearchNavigationDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun selectingInvertFromGeneralRevealsAndScrollsToThePreviouslyCollapsedOcrControl() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var search: String
            lateinit var placeholder: String
            lateinit var result: String
            lateinit var control: String
            scenario.onActivity { activity ->
                search = activity.getString(R.string.settings_search_btn)
                placeholder = activity.getString(R.string.settings_search_placeholder)
                result = activity.getString(R.string.settings_search_item_invert)
                control = activity.getString(R.string.settings_preprocess_invert)
                activity.setContent {
                    MaterialTheme {
                        SettingsScreen(
                            onBack = {}, onOpenGlossary = {}, onOpenDictionaryLibrary = {},
                            listState = rememberLazyListState(), initialSection = "general",
                        )
                    }
                }
            }
            compose.onNodeWithContentDescription(search).performClick()
            compose.onNode(hasSetTextAction() and hasText(placeholder)).performTextInput(result)
            compose.onNode(hasText(result) and hasClickAction() and !hasSetTextAction()).performClick()
            compose.waitUntil(10_000) {
                runCatching { compose.onNodeWithText(control).assertIsDisplayed() }.isSuccess
            }
            compose.onNodeWithText(control).assertIsDisplayed()
            compose.onNodeWithContentDescription(search).assertIsDisplayed()
        }
    }
}
