package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.R
import dev.clickn.translate.tts.SystemTtsVoiceOption
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsSystemVoicePickerDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun largeVoiceMenuScrollsToLastItemAndFailedRefreshDoesNotMarkAPreferenceUnavailable() {
        val choices = List(210) { i -> SystemTtsVoiceOption("Device voice $i", "en-US", i % 2 == 0) }
        var selected by mutableStateOf("My preferred voice")
        var loading by mutableStateOf(true)
        var error by mutableStateOf<String?>(null)
        lateinit var unavailable: String
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                unavailable = activity.getString(R.string.settings_tts_system_voice_unavailable, selected)
                activity.setContent {
                    MaterialTheme {
                        Column(Modifier.width(292.dp)) {
                            SystemTtsVoicePicker(selected, choices, loading, error, { selected = it }, {})
                        }
                    }
                }
            }
            compose.onNodeWithText("My preferred voice").assertIsDisplayed()
            compose.runOnIdle { loading = false; error = "Refresh failed" }
            compose.onNodeWithText("My preferred voice").assertIsDisplayed()
            compose.runOnIdle { error = null }
            compose.onNodeWithText(unavailable).performClick()
            val lastVoice = choices.last().name
            compose.onAllNodesWithText(lastVoice).assertCountEquals(0)
            compose.onNode(hasScrollToIndexAction()).performScrollToIndex(choices.size)
            compose.onNodeWithText(lastVoice).performClick()
            compose.onNode(hasScrollToIndexAction()).assertDoesNotExist()
            compose.runOnIdle { assertEquals(lastVoice, selected) }
        }
    }
}