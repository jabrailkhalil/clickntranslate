package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.net.Uri
import androidx.activity.compose.setContent
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class GalleryPreviewDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun tallImagesFitBetweenTitleAndNavigationAndSwipeFromTheSelectedPage() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val directory = File(context.cacheDir, "preview-test-${System.nanoTime()}")
        check(directory.mkdir())
        val frames = InstrumentationRegistry.getArguments().getString("galleryFrames")?.let { name ->
            require(name.matches(Regex("[A-Za-z0-9_-]{1,40}")))
            File(context.filesDir, "qa-gallery-preview/$name").apply { check(isDirectory || mkdirs()) }
        }
        try {
            val originals = listOf(Color.RED, Color.BLUE).mapIndexed { index, color ->
                val file = File(directory, "$index.png")
                val image = Bitmap.createBitmap(240, 720, Bitmap.Config.ARGB_8888)
                try {
                    image.eraseColor(color)
                    val canvas = Canvas(image)
                    canvas.drawRect(0f, 0f, 240f, 14f, Paint().apply { this.color = Color.MAGENTA })
                    canvas.drawRect(0f, 706f, 240f, 720f, Paint().apply { this.color = Color.GREEN })
                    file.outputStream().use { check(image.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                } finally { image.recycle() }
                Uri.fromFile(file).toString()
            }
            ActivityScenario.launch(MainActivity::class.java).use { session ->
                lateinit var labels: List<String>
                lateinit var close: String
                session.onActivity { activity ->
                    labels = listOf(1, 2).map { activity.getString(R.string.gallery_preview_selected_name, it) }
                    close = activity.getString(R.string.gallery_preview_close)
                    activity.setContent {
                        activity.MainWindowTheme(ThemeMode.LIGHT) {
                            GalleryTranslationConfirmScreen(originals, { fail("Selection changed") },
                                { fail("Left the gallery") }, { fail("Created an unexpected task") })
                        }
                    }
                }
                val second = compose.onNode(hasContentDescription(labels.last()) and hasClickAction())
                // In landscape or with a large font the lazy list initially composes
                // only the settings card. Reveal the photo row before locating its tiles.
                compose.onNode(hasScrollToIndexAction()).performScrollToKey("photos")
                if (frames != null) captureUiFixture(compose, frames, "selection")
                second.assertIsDisplayed().assertIsEnabled().performTouchInput { click() }
                fun inspect(index: Int, expected: Int): Pair<Int, Int> {
                    val label = labels[index]
                    val image = compose.onNode(hasContentDescription(label) and hasAnyAncestor(isDialog()))
                    compose.waitUntil(10_000) { image.isDisplayed() && compose.onNodeWithText(label).isDisplayed() }
                    compose.waitForIdle()
                    val title = compose.onNodeWithText(label).fetchSemanticsNode()
                    val titleBottom = compose.runOnIdle { title.boundsInWindow.bottom.toInt() }
                    var navigation = 0
                    session.onActivity { activity ->
                        val root = checkNotNull(ViewCompat.getRootWindowInsets(activity.window.decorView))
                        navigation = root.getInsets(WindowInsetsCompat.Type.navigationBars()).bottom
                    }
                    if (frames != null) captureUiFixture(compose, frames, "preview-$index")
                    // The image node can be attached before SurfaceFlinger presents
                    // the decoded pixels. Wait for the selected page, independently
                    // of whether the optional screenshot recorder is enabled.
                    var presented: Bitmap? = null
                    compose.waitUntil(5_000) {
                        val shot = requireNotNull(instrumentation.uiAutomation.takeScreenshot())
                        if (shot.getPixel(shot.width / 2, shot.height / 2) == expected) {
                            presented = shot
                            true
                        } else {
                            shot.recycle()
                            false
                        }
                    }
                    val frame = requireNotNull(presented)
                    try {
                        val x = frame.width / 2
                        assertEquals("Wrong preview", expected, frame.getPixel(x, frame.height / 2))
                        val top = (0 until frame.height).firstOrNull { frame.getPixel(x, it) == Color.MAGENTA } ?: -1
                        val bottom = (0 until frame.height).lastOrNull { frame.getPixel(x, it) == Color.GREEN } ?: frame.height
                        return (top - titleBottom) to (frame.height - navigation - bottom - 1)
                    } finally { frame.recycle() }
                }
                val last = inspect(1, Color.BLUE)
                compose.onNode(hasContentDescription(labels.last()) and hasAnyAncestor(isDialog()))
                    .performTouchInput { swipeRight() }
                val first = inspect(0, Color.RED)
                compose.onNodeWithContentDescription(close).assertIsDisplayed().performClick()
                compose.onAllNodes(isDialog()).assertCountEquals(0)
                second.assertIsDisplayed()
                for ((top, bottom) in listOf(last, first)) {
                    assertTrue("Image crosses the title or navigation bar: top=$top bottom=$bottom", top >= 0 && bottom >= 0)
                }
            }
        } finally {
            directory.deleteRecursively()
        }
    }
}
