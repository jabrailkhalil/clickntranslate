package dev.clickn.translate.capture

import org.junit.Assert.*
import org.junit.Test

class FrameDeduperSignatureTest {
    @Test fun gradientKeepsRowOrderAndDirectionAndIgnoresAlpha() {
        val colors = IntArray(72) { ((8 - it % 9) * 20) * 0x10101 }
        assertEquals(-1L, FrameDeduper.signature(colors))
        assertEquals(0L, FrameDeduper.signature(colors.reversedArray()))
        colors.fill(0xff808080.toInt())
        colors[0] = 0x00aaaaaa
        assertEquals(Long.MIN_VALUE, FrameDeduper.signature(colors))
    }

    @Test fun skippedFramesStillBecomeTheNextReference() {
        val d = FrameDeduper(1)
        assertFalse(d.observe(0))
        assertTrue(d.observe(1))
        assertTrue(d.observe(3))
        assertFalse(d.observe(15))
        d.reset()
        assertFalse(d.observe(15))
    }
}
