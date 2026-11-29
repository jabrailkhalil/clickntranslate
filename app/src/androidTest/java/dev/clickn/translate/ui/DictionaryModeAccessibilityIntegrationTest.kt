package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import dev.clickn.translate.data.DictionaryLookupMode
import org.junit.Rule
import org.junit.Test

class DictionaryModeAccessibilityIntegrationTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun theEntireModeRowAnnouncesItsSelectedStateAndAcceptsTheAction() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    var selected by remember { mutableStateOf(false) }
                    DictionaryModeRow(
                        option = DictionaryLookupMode.OFFLINE,
                        selected = selected,
                        onlineAvailable = true,
                        onClick = { selected = true },
                    )
                }
            }
            val row = compose.onNode(SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.RadioButton))
            row.assertIsNotSelected().performClick()
            row.assertIsSelected()
        }
    }
}
