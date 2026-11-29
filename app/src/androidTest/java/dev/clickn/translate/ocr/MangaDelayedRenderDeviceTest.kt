package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MangaDelayedRenderDeviceTest {
    @Test fun translatedTextIsDrawnInsideTheRepairedBubbleInBothDirections() = runBlocking {
        val w = 168
        val h = 112
        val member = IntRect(51, 39, 110, 70)
        val bubble = IntRect(10, 8, 158, 104)
        val ink = BooleanArray(w * h) { i ->
            val x = i % w
            val y = i / w
            x in 56..105 && y in 44..63 && ((x - 56) % 13 in 0..2 || y in 52..54)
        }
        val source = IntArray(w * h) { if (ink[it]) Color.BLACK else Color.WHITE }
        val mask = BubbleSegmentationPostprocessor.InstanceMask(bubble.left, bubble.top, bubble.width,
            bubble.height, BooleanArray(bubble.width * bubble.height) { true })
        val group = BubbleModelRegrouper.Group(BubbleModelRegrouper.Source.MODEL, 0, bubble, member, listOf(0))
        val manager = MangaDelayedMaskDebugSessionManager()
        manager.publish(MangaDelayedMaskDebugSessionManager.Input(w, h, source, ink, listOf(member), listOf(group), listOf(mask)))
        val block = TextBlock("原文", Rect(member.left, member.top, member.right, member.bottom))
        val batch = requireNotNull(manager.claim(w, h, 1f, listOf(block)))
        assertNull(manager.claim(w, h, 1f, listOf(block)))
        val ready = manager.prepare(batch, setOf(0))
        assertEquals(1, ready.modelBackgroundPatches.size)
        for ((name, direction) in listOf("horizontal" to TextOrientation.HORIZONTAL_LTR, "vertical" to TextOrientation.VERTICAL_RTL)) {
            val done = manager.finish(ready, setOf(0), mapOf(0 to "月光"), direction, false) { visible ->
                assertEquals(listOf(ShapeAwareBubblePatch.Role.SHAPE_TRANSLATION), visible.map { it.role })
                visible.size
            }
            assertTrue(done.shapeLayoutDecisions.single().accepted)
            assertEquals(1, done.displayedPatchCount)
            val patch = done.shapeAwarePatches.single()
            assertEquals(bubble, patch.bounds)
            assertTrue("translated glyphs rendered", patch.pixels.any { Color.alpha(it) > 128 && Color.red(it) < 64 })
            val page = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
            try {
                page.setPixels(source, 0, w, 0, 0, w, h)
                val layer = Bitmap.createBitmap(patch.pixels, bubble.width, bubble.height, Bitmap.Config.ARGB_8888)
                try { Canvas(page).drawBitmap(layer, bubble.left.toFloat(), bubble.top.toFloat(), null) } finally { layer.recycle() }
                val target = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
                File(target, "qa-manga-delayed-$name.png").outputStream().use { assertTrue(page.compress(Bitmap.CompressFormat.PNG, 100, it)) }
            } finally { page.recycle() }
        }
    }
}
