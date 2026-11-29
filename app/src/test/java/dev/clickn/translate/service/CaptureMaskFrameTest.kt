package dev.clickn.translate.service

import dev.clickn.translate.capture.CaptureContentOrientationPolicy
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.ShapeAwareBubblePatch
import org.junit.Assert.*
import org.junit.Test

class CaptureMaskFrameTest {
    @Test fun aPixelFromTheHalfTurnIsRestoredToTheOppositeCornerOnEveryRotationAndScale() {
        val width = 74
        val height = 101
        for (angle in listOf(0, 90, 180, 270)) for (scale in listOf(1, 2)) {
            val inputWidth = CaptureContentOrientationPolicy.rotatedWidth(width, height, angle)
            val inputHeight = CaptureContentOrientationPolicy.rotatedHeight(width, height, angle)
            val initial = CaptureMaskFrame(width, height, inputWidth * scale, inputHeight * scale, angle, scale.toFloat())
            val second = initial.halfTurn()
            val color = 0xff513d26.toInt()
            val label = ShapeAwareBubblePatch(0, IntRect(7, 13, 8, 14), intArrayOf(color), scale.toFloat(), listOf(2))
            fun restore(f: CaptureMaskFrame) = CaptureContentOrientationPolicy.mapPatchesToOriginal(listOf(label),
                f.scaledDisplayWidth, f.scaledDisplayHeight, f.rotation).single()
            val before = restore(initial)
            val after = restore(second)
            val key = "angle=$angle scale=$scale"
            assertEquals(key, initial, second.halfTurn())
            assertEquals(key, width * scale, second.scaledDisplayWidth)
            assertEquals(key, height * scale, second.scaledDisplayHeight)
            assertEquals(key, second.scaledDisplayWidth - 1 - before.bounds.left, after.bounds.left)
            assertEquals(key, second.scaledDisplayHeight - 1 - before.bounds.top, after.bounds.top)
            assertEquals(key, color, after.pixels.single())
            assertEquals(key, listOf(2), after.blockIndices)
        }
    }
}
