package dev.clickn.translate.ui

import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.ComposeTestRule

private fun SemanticsNode.findControl(matcher: SemanticsMatcher): SemanticsNode? {
    if (!layoutInfo.isAttached || !layoutInfo.isPlaced) return null
    if (matcher.matches(this)) return this
    return children.firstNotNullOfOrNull { it.findControl(matcher) }
}

/** Reveal an action in a vertical lazy list, including a control inside a tall card. */
internal fun ComposeTestRule.scrollToControl(
    list: SemanticsNodeInteraction,
    matcher: SemanticsMatcher,
): SemanticsNodeInteraction {
    // Compose 1.7 walks children and measures scroll distances on the instrumentation
    // thread in performScrollToNode. The IME can trigger layout at the same time.
    // Let Espresso synchronize each lookup, then measure and scroll together on the UI thread.
    repeat(24) { step ->
        val node = list.fetchSemanticsNode()
        val visible = runOnUiThread {
            val viewport = node.boundsInWindow
            check(!viewport.isEmpty) { "Empty list viewport for ${matcher.description}" }
            val target = node.findControl(matcher)
            val range = node.config[SemanticsProperties.VerticalScrollAxisRange]
            if (target == null && step == 0 && range.value() > 0f) {
                check(requireNotNull(node.config[SemanticsActions.ScrollToIndex].action)(0))
                return@runOnUiThread false
            }
            val distance = if (target == null) {
                check(range.value() < range.maxValue()) { "Reached end of list looking for ${matcher.description}" }
                viewport.height / 2f
            } else {
                val top = target.positionInWindow.y
                val bottom = top + target.size.height
                when {
                    top < viewport.top -> top - viewport.top
                    bottom > viewport.bottom -> bottom - viewport.bottom
                    else -> return@runOnUiThread true
                }
            }
            check(requireNotNull(node.config[SemanticsActions.ScrollBy].action)(0f, distance))
            false
        }
        if (visible) return onNode(matcher).assertIsDisplayed()
    }
    throw AssertionError("Could not fully reveal ${matcher.description} within 24 scrolls")
}
