package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import dev.clickn.translate.R
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class ModelDownloadCancelDialogInteractionTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun dismissingOrRebindingTheRowCannotCancelWorkAndConfirmationIsConsumedOnce() {
        val owner = mutableStateOf("first")
        val cancelled = mutableListOf<String>()
        lateinit var cancel: String
        lateinit var confirm: String
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                cancel = activity.getString(R.string.model_download_cancel)
                confirm = activity.getString(R.string.model_download_cancel_confirm_ok)
                activity.setContent {
                    val job = owner.value
                    ModelDownloadCancelButton(job) { cancelled.add(job) }
                }
            }
            val open = compose.onNode(hasText(cancel) and !hasAnyAncestor(isDialog()))
            val yes = compose.onNode(hasText(confirm) and hasAnyAncestor(isDialog()))
            open.performClick()
            compose.onNode(hasText(cancel) and hasAnyAncestor(isDialog())).performClick()
            yes.assertDoesNotExist()
            open.performClick()
            val staleClick = requireNotNull(yes.fetchSemanticsNode().config[SemanticsActions.OnClick].action)
            compose.runOnIdle { owner.value = "second" }
            yes.assertDoesNotExist()
            compose.runOnIdle {
                staleClick()
                assertEquals(emptyList<String>(), cancelled)
            }
            open.performClick()
            val activeClick = requireNotNull(yes.fetchSemanticsNode().config[SemanticsActions.OnClick].action)
            compose.runOnIdle {
                activeClick()
                activeClick()
                assertEquals(listOf("second"), cancelled)
            }
        }
    }
}
