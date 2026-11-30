package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.os.SystemClock
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Assert.fail

/** Wait for WindowManager as well as Compose, then archive the full-resolution frame. */
internal fun ComposeTestRule.captureStableFrame(file: File, frameReady: (Bitmap) -> Boolean = { true }) {
    waitForIdle()
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    instrumentation.waitForIdleSync()
    var previous: IntArray? = null
    var steady = 0
    val until = SystemClock.uptimeMillis() + 6_000
    while (SystemClock.uptimeMillis() < until) {
        val frame = requireNotNull(instrumentation.uiAutomation.takeScreenshot())
        try {
            val sample = if (frameReady(frame)) sampleAppArea(frame) else null
            steady = if (sample != null && sample.contentEquals(previous)) steady + 1 else 0
            previous = sample
            if (steady >= 2) {
                file.outputStream().use { assertTrue(frame.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                return
            }
        } finally {
            frame.recycle()
        }
        SystemClock.sleep(120)
    }
    fail("No stable frame with the expected content was captured for " + file.name)
}

private fun sampleAppArea(bitmap: Bitmap): IntArray {
    val small = Bitmap.createScaledBitmap(bitmap, 96, 96, true)
    val readable = if (small.config == Bitmap.Config.HARDWARE) small.copy(Bitmap.Config.ARGB_8888, false) else small
    try {
        return IntArray(96 * 76).also { readable.getPixels(it, 0, 96, 0, 10, 96, 76) }
    } finally {
        if (readable !== small) readable.recycle()
        if (small !== bitmap) small.recycle()
    }
}
