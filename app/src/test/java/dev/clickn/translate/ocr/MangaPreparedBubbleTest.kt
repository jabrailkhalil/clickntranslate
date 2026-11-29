package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.DelayedTextEraseMaskBuilder.ConfirmedBlock
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class MangaPreparedBubbleTest {
    private fun scene(protected: List<IntRect> = emptyList()): MangaDelayedMaskDebugSessionManager.Batch {
        val width = 168
        val height = 112
        val text = IntRect(51, 39, 110, 70)
        val bubble = IntRect(10, 8, 158, 104)
        val lines = BooleanArray(width * height) { i ->
            val x = i % width
            val y = i / width
            x in 56..105 && y in 44..63 && ((x - 56) % 13 in 0..2 || y in 52..54)
        }
        val source = IntArray(lines.size) { if (lines[it]) 0xff000000.toInt() else 0xffffffff.toInt() }
        val mask = BubbleSegmentationPostprocessor.InstanceMask(bubble.left, bubble.top, bubble.width, bubble.height,
            BooleanArray(bubble.width * bubble.height) { true })
        val group = BubbleModelRegrouper.Group(BubbleModelRegrouper.Source.MODEL, 0, bubble, text, listOf(0))
        val input = MangaDelayedMaskDebugSessionManager.Input(width, height, source, lines, listOf(text),
            listOf(group), listOf(mask), protectedSourceBounds = protected)
        return MangaDelayedMaskDebugSessionManager.Batch(1L, input, listOf(ConfirmedBlock(0, listOf(text), text)),
            emptyList(), 1f)
    }

    @Test fun preparingABubbleRepairsTheInkAndLeavesTheRestOfThePageUntouched() = runBlocking {
        val manager = MangaDelayedMaskDebugSessionManager()
        val batch = scene()
        val ready = manager.prepare(batch, setOf(0))
        val patch = ready.modelBackgroundPatches.single()
        assertEquals(ShapeAwareBubblePatch.Role.TEXT_BACKGROUND, patch.role)
        assertTrue(ready.textBackgroundPatches.isEmpty())
        val ink = batch.input.candidateTextMask.indices.filter { batch.input.candidateTextMask[it] }
        assertTrue(ink.size > 200)
        for (i in ink) {
            val local = (i / batch.input.width - patch.bounds.top) * patch.bounds.width + i % batch.input.width - patch.bounds.left
            assertEquals(0xffffffff.toInt(), patch.pixels[local])
            assertEquals(0xff000000.toInt(), batch.input.sourceArgb[i])
        }
        assertEquals(0, patch.pixels.first())
    }

    @Test fun protectedCaptionCannotBeErasedByARepairOrByAReplacementGlyph() = runBlocking {
        val exempt = IntRect(54, 40, 80, 66)
        val manager = MangaDelayedMaskDebugSessionManager()
        val ready = manager.prepare(scene(listOf(exempt)), setOf(0))
        val background = ready.modelBackgroundPatches.single()
        for (y in exempt.top until exempt.bottom) for (x in exempt.left until exempt.right) {
            assertEquals(0, background.pixels[(y - background.bounds.top) * background.bounds.width + x - background.bounds.left])
        }
        val done = manager.finish(ready, setOf(0), mapOf(0 to "Moon"), TextOrientation.HORIZONTAL_LTR, false) { shown ->
            assertTrue(shown.none { it.replacesBlockViews })
            shown.size
        }
        assertEquals("REJECTED_OCR_SOURCE_PROTECTED", done.shapeLayoutDecisions.single().reason)
        assertFalse(done.shapeLayoutDecisions.single().accepted)
    }
}
