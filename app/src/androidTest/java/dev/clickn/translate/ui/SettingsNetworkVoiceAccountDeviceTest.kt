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
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsNetworkVoiceAccountDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun customEndpointCanBeEditedWithoutChangingOtherAccountsAndTokenPlanShowsRestriction() {
        val form = EditorNetworkVoices()
        var provider by mutableIntStateOf(0)
        lateinit var official: String
        lateinit var custom: String
        lateinit var address: String
        lateinit var plan: String
        lateinit var warning: String
        lateinit var defaultMiniMax: String
        lateinit var keyLabel: String
        lateinit var reveal: String
        lateinit var conceal: String
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                official = activity.getString(form.mimoAccount.plans.first().first)
                plan = activity.getString(form.mimoAccount.plans.last().first)
                defaultMiniMax = activity.getString(form.miniMaxAccount.plans.first().first)
                custom = activity.getString(R.string.settings_tts_endpoint_custom)
                warning = activity.getString(R.string.settings_tts_mimo_token_plan_restriction)
                address = activity.getString(R.string.settings_tts_api_base_url)
                keyLabel = activity.getString(R.string.settings_tts_api_key)
                reveal = activity.getString(R.string.secret_show)
                conceal = activity.getString(R.string.secret_hide)
                activity.setContent {
                    MaterialTheme {
                        Column(Modifier.width(290.dp)) {
                            NetworkVoiceAccount(if (provider == 0) form.mimoAccount else form.miniMaxAccount)
                        }
                    }
                }
            }
            compose.onNodeWithText(official).assertIsDisplayed().performClick()
            compose.onNodeWithText(custom).performClick()
            compose.onNode(hasSetTextAction() and hasText(address)).performTextReplacement("https://speech.example.test/v1")
            compose.onNode(hasSetTextAction() and hasText(keyLabel)).performTextReplacement("sample-mimo-key")
            compose.onNodeWithContentDescription(reveal).performClick()
            compose.onNodeWithContentDescription(conceal).assertIsDisplayed()
            compose.runOnIdle { assertEquals("https://speech.example.test/v1", form.mimoBaseUrl.value); provider = 1 }
            compose.onNodeWithText(defaultMiniMax).assertIsDisplayed()
            compose.onNodeWithText(warning).assertDoesNotExist()
            compose.onNodeWithContentDescription(reveal).assertIsDisplayed()
            compose.onNode(hasSetTextAction() and hasText(keyLabel)).performTextReplacement("sample-minimax-key")
            compose.runOnIdle { provider = 0 }
            compose.onNodeWithContentDescription(reveal).assertIsDisplayed()
            compose.onNodeWithText("https://speech.example.test/v1").assertIsDisplayed()
            compose.onNodeWithText(custom).performClick()
            compose.onNodeWithText(plan).performClick()
            compose.onNodeWithText(warning).assertIsDisplayed()
            compose.onNode(hasSetTextAction() and hasText(address)).assertDoesNotExist()
            compose.runOnIdle {
                assertEquals(form.mimoAccount.plans.last().second, form.mimoBaseUrl.value)
                assertEquals(form.miniMaxAccount.plans.first().second, form.miniMaxBaseUrl.value)
                assertEquals("sample-minimax-key", form.miniMaxApiKey.value)
                assertEquals("sample-mimo-key", form.mimoApiKey.value)
            }
        }
    }
}
