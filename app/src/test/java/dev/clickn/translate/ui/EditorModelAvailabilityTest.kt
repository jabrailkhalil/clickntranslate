package dev.clickn.translate.ui

import dev.clickn.translate.download.ModelDownloadSpec
import dev.clickn.translate.download.ModelReadiness
import org.junit.Assert.*
import org.junit.Test

class EditorModelAvailabilityTest {
    @Test fun installedButUnsupportedModelsNeverAppearUsable() {
        val model = ModelDownloadSpec.tesseractArabic()
        fun check(hasFile: Boolean, capable: Boolean) = describeModel(ModelReadiness(model, hasFile, capable, 5_120L),
            1024L, { "missing" }, { "unsupported" }, { "$it KiB" })
        assertEquals("5 KiB", check(true, true).status)
        assertTrue(check(true, true).ready)
        assertEquals("missing", check(false, true).status)
        for (hasFile in listOf(false, true)) {
            assertEquals("unsupported", check(hasFile, false).status)
            assertFalse(check(hasFile, false).ready)
        }
    }
}
