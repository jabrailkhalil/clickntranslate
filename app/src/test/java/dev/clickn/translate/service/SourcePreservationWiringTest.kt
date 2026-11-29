// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.service

import android.graphics.Rect
import dev.clickn.translate.data.MergeStrength
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.glossary.SourcePreservationPlan
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.translate.planPageTranslationUnits
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class SourcePreservationWiringTest {
    @Test fun ordinaryAndAutomaticPagesSubmitOnlyRetainedBlocksToRendering() {
        val source = File("src/main/java/dev/clickn/translate/service/CaptureService.kt").readText()
        val automatic = source.substringAfter("private suspend fun deliverStableLoopBlocks(").substringBefore("private suspend fun showRecognitionBoxes(")
        val ordinary = source.substringAfter("val sourcePreservationPlan = sourcePreservationService.plan(blocks, settings)")
            .substringBefore("} catch (cancelled: CancellationException)")
        for ((entry, ordered) in listOf(automatic to "page", ordinary to "translationBlocks")) {
            val order = entry.indexOf("captureVisualReadingOrder(")
            val vision = entry.indexOf("prepareVisualTranslationSettings(", order)
            val rendering = entry.indexOf("presentRecognizedPage(diagId, $ordered", vision)
            assertTrue("skips all-preserved pages", entry.indexOf(".isEmpty())", 0) in 0 until vision)
            assertTrue("retained order reaches vision before presentation", 0 <= order && order < vision && vision < rendering)
        }
    }

    @Test fun removingBlocksPreservesTheirGeometryInBothOutputModes() {
        fun block(text: String, left: Int, top: Int) = TextBlock(text, Rect().apply {
            this.left = left; this.top = top; right = left + 45; bottom = top + 16
        })
        val originals = listOf(block("header", 0, 0), block("middle", 0, 80), block("last", 0, 130))
        val retained = SourcePreservationPlan.from(originals, setOf(1)).retainedBlocks
        assertSame(originals[0], retained.first())
        assertSame(originals[2], retained.last())
        for (mode in RenderMode.entries) {
            val settings = Settings(renderMode = mode, mergeAdjacentBlocks = true, mergeStrength = MergeStrength.ALL)
            val visible = captureVisualReadingOrder(retained, TextOrientation.HORIZONTAL_LTR, settings)
            val requests = planPageTranslationUnits(visible, mode, true, MergeStrength.ALL)
            val expected = if (mode == RenderMode.BLOCKS) listOf("header", "last") else listOf("header last")
            assertEquals(expected, requests.map { it.sourceText })
            assertEquals("style and mask see identical source blocks", retained, visible)
        }
    }
}
