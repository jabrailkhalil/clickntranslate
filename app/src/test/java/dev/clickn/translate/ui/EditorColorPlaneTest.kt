package dev.clickn.translate.ui

import org.junit.Assert.*
import org.junit.Test

class EditorColorPlaneTest {
    @Test fun everyEdgeKeepsTheRingInsideAndTouchAtTheDisplayedCenterRecoversTheColor() {
        for (width in listOf(200f, 320f, 766f)) for (height in listOf(130f, 450f)) for (radius in listOf(7.7f, 11f, 33f)) {
            val plane = EditorColorPlane(width, height, radius)
            for (s in listOf(0f, 0.27f, 1f)) for (v in listOf(0f, 0.54f, 1f)) {
                val x = plane.markerX(s)
                val y = plane.markerY(v)
                assertTrue(x - radius >= -0.001f && x + radius <= width + 0.001f)
                assertTrue(y - radius >= -0.001f && y + radius <= height + 0.001f)
                val picked = plane.selection(x, y)
                assertEquals(s, picked.saturation, 0.0001f)
                assertEquals(v, picked.value, 0.0001f)
            }
            assertEquals(0f, plane.selection(-100f, 0f).saturation, 0f)
            assertEquals(0f, plane.selection(0f, height + 100f).value, 0f)
        }
    }
    @Test fun narrowViewportCannotCreateAnInvertedDrawingRange() {
        val plane = EditorColorPlane(10f, 200f, 18f)
        assertEquals(5f, plane.radius, 0f)
        assertEquals(5f, plane.markerX(0f), 0f)
        assertEquals(0f, EditorColorPlane(0f, 0f, 16f).radius, 0f)
    }
}