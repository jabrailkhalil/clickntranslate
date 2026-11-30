package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.view.View
import android.view.ViewGroup
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.R
import dev.clickn.translate.data.*
import dev.clickn.translate.overlay.StyledTranslationTextView
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayPreviewRenderingTest {
    @get:Rule val ui = createEmptyComposeRule()

    private fun findTextHost(view: View): StyledTranslationTextView? {
        if (view is StyledTranslationTextView) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) {
            findTextHost(view.getChildAt(i))?.let { return it }
        }
        return null
    }

    @Test fun changingThePreviewUpdatesTheTextAndPaintsEveryCustomFrame() {
        val border = 0xff00c864.toInt()
        val background = 0xff111e30.toInt()
        var frame by mutableStateOf(BorderStyle.SOLID)
        var mode by mutableStateOf(RenderMode.BLOCKS)
        var locked by mutableStateOf(false)
        var content by mutableStateOf(FloatingWindowContentMode.SRC_AND_DST)
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var samples: File
            scenario.onActivity { activity ->
                samples = File(activity.filesDir, "qa-settings-preview").apply { mkdirs() }
                activity.setContent {
                    MaterialTheme {
                        Box(Modifier.width(296.dp).testTag("preview-surface")) {
                            OverlayPreviewCard(mode, content, locked, OverlayTheme.CUSTOM,
                                background, -1, border, 3f, frame, 18f, 1f, null, OverlayTextStyle())
                        }
                    }
                }
            }
            for (style in BorderStyle.entries) {
                ui.runOnIdle {
                    frame = style
                    mode = if (style == BorderStyle.SOLID) RenderMode.BLOCKS else RenderMode.FLOATING_WINDOW
                    locked = style == BorderStyle.DOUBLE
                    content = if (locked) FloatingWindowContentMode.DST_ONLY else FloatingWindowContentMode.SRC_AND_DST
                }
                ui.waitForIdle()
                scenario.onActivity { activity ->
                    val host = requireNotNull(findTextHost(activity.window.decorView))
                    val sample = activity.getString(R.string.settings_overlay_preview_sample)
                    val lines = sample.lines()
                    assertEquals(-1, host.currentTextColor)
                    if (mode == RenderMode.BLOCKS) assertEquals(sample, host.text.toString())
                    else {
                        val translated = lines.drop(1).joinToString("\n").ifBlank { sample }
                        assertTrue(host.text.toString().contains(translated))
                        if (content == FloatingWindowContentMode.DST_ONLY && translated != sample && lines.first() !in translated) {
                            assertFalse(host.text.toString().contains(lines.first()))
                        }
                    }
                }
                val bitmap = ui.onNodeWithTag("preview-surface").captureToImage().asAndroidBitmap()
                val pixels = IntArray(bitmap.width * bitmap.height)
                bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
                assertTrue("Missing fill for " + style, pixels.count { it == background } > bitmap.width)
                val ink = if (style == BorderStyle.GROOVE) dev.clickn.translate.overlay.panelShade(border, true) else border
                assertTrue("Missing frame for " + style, pixels.count { it == ink } > bitmap.width / 4)
                File(samples, style.name + ".png").outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
            }
        }
    }
}
