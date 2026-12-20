package dev.clickn.translate.ui

import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode

/** Reveal an action in a vertical lazy list, including a control inside a tall card. */
internal fun ComposeTestRule.scrollToControl(
    list: SemanticsNodeInteraction,
    matcher: SemanticsMatcher,
): SemanticsNodeInteraction {
    fun viewport() = list.fetchSemanticsNode().let { node -> runOnUiThread { node.boundsInWindow } }

    // The IME can resize the list between composing the item and scrolling to its child.
    // Recalculate the destination only when the viewport actually changed. Never replay a tap.
    val before = viewport()
    list.performScrollToNode(matcher)
    if (viewport() != before) list.performScrollToNode(matcher)
    return onNode(matcher).performScrollTo().assertIsDisplayed()
}
