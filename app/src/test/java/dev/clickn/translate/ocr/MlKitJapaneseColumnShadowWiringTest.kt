// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MlKitJapaneseColumnShadowWiringTest {

    @Test
    fun shadowRecognition_isDebugOnlyAndReplacesOnlyAcceptedSourceLines_tableDriven() {
        val source = source("app/src/main/java/dev/clickn/translate/ocr/MlKitOcrEngine.kt")

        data class Case(val name: String, val marker: String)
        listOf(
            Case("shadow path is guarded by debug build", "if (BuildConfig.DEBUG)"),
            Case("symbol geometry is collected during first pass", "readSdk(image, Script.JAPANESE, glyphs)"),
            Case("geometry conflict policy gates extra recognition", "if (!plan.shouldRunShadowRecognition) return"),
            Case("every detected region receives an upright attempt", "for ((index, region) in regions.withIndex())"),
            Case("symbol runs expand to complete line regions", "MlKitJapaneseRegionPolicy.expand"),
            Case("rotation attempts are selected by structural fallback policy", "MlKitJapaneseRotationFallbackPolicy.next"),
            Case("rotated output returns to upright reading coordinates", "MlKitJapaneseShadowReadingPolicy.orderVerticalRtl"),
            Case("debug output records restored geometry", "it.boundingBox.toShortString()"),
            Case("selection combines structure completeness and confidence", "MlKitJapaneseShadowSelectionPolicy.select"),
            Case("debug images are saved to an explicit cache folder", "mlkit_japanese_shadow"),
            Case("accepted debug regions replace their own source lines", "MlKitJapaneseShadowRepairPolicy.apply(first, repairs)"),
            Case("release path keeps first pass", "else readSdk(image, Script.JAPANESE)"),
            Case("repaired boxes return to input coordinates", "sourceBoxes = it.sourceBoxes.map(sizing::mapRectToInput)"),
        ).forEach { case ->
            assertTrue(case.name, source.contains(case.marker))
        }

        assertFalse("selection failure must keep original lines", source.contains("selection.selected!!"))
        assertFalse("local regions must not be truncated to a fixed count", source.contains("MAX_JAPANESE_SHADOW_REGIONS"))
    }

    private fun source(path: String): String = listOf(
        File("../$path"),
        File(path),
    ).firstOrNull(File::isFile)?.readText()?.replace("\r\n", "\n") ?: error("Source not found: $path")
}
