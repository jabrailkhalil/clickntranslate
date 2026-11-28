package dev.clickn.translate.data

import org.junit.Assert.*
import org.junit.Test

class RequestImageDiagnosticsTest {
    @Test fun diagnosticsOmitScreenshotDataSourceTextAndItsContentFingerprint() {
        val item = RuntimeVisualTextItem(1, "private-text", 0, 2, 800, 600)
        val image = RuntimeTranslationVisualContext("image/png", "private-base64", 800, 600, 42,
            "private-digest", listOf(item), false)
        assertFalse(item.toString().contains("private"))
        assertFalse(image.toString().contains("private"))
        assertTrue(image.toString().contains("800"))
        assertEquals("private-base64", image.copy().base64Data)
    }
}
