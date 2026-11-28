package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.os.SystemClock
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import kotlin.math.roundToInt
import org.json.JSONArray
import org.json.JSONObject

internal fun captureUiFixture(compose: ComposeTestRule, directory: File, name: String) {
    compose.waitForIdle()
    val instrument = InstrumentationRegistry.getInstrumentation()
    instrument.waitForIdleSync()
    SystemClock.sleep(300) // Include the native dialog window transition in captures.
    val roots = compose.onAllNodes(isRoot(), useUnmergedTree = true).fetchSemanticsNodes()
    val tree = compose.runOnIdle {
        JSONArray().apply { roots.forEach { put(semanticNode(it)) } }
    }
    File(directory, "$name.json").writeText(tree.toString(2))
    val image = requireNotNull(instrument.uiAutomation.takeScreenshot()) { "Display capture for $name" }
    try {
        File(directory, "$name.png").outputStream().use {
            check(image.compress(Bitmap.CompressFormat.PNG, 100, it))
        }
    } finally {
        image.recycle()
    }
}

private fun semanticNode(node: SemanticsNode): JSONObject = JSONObject().apply {
    val config = node.config
    val bounds = node.boundsInWindow
    put("bounds", JSONArray(listOf(bounds.left, bounds.top, bounds.right, bounds.bottom).map { it.roundToInt() }))
    config.getOrNull(SemanticsProperties.Text)?.let { put("text", JSONArray(it.map { part -> part.text })) }
    config.getOrNull(SemanticsProperties.ContentDescription)?.let { put("description", JSONArray(it)) }
    config.getOrNull(SemanticsProperties.EditableText)?.let { put("editable", it.text) }
    config.getOrNull(SemanticsProperties.Role)?.let { put("role", it.toString()) }
    if (SemanticsActions.OnClick in config) put("click", true)
    if (SemanticsProperties.Disabled in config) put("disabled", true)
    val nested = node.children
    if (nested.isNotEmpty()) put("children", JSONArray().apply { nested.forEach { put(semanticNode(it)) } })
}
