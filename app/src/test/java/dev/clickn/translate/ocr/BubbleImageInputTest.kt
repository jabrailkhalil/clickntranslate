package dev.clickn.translate.ocr

import java.nio.FloatBuffer
import org.junit.Assert.assertArrayEquals
import org.junit.Test

class BubbleImageInputTest {
    @Test fun rgbRowsRespectChannelOrderOffsetAndPadding() {
        val planes = FloatArray(12) { -1f }
        val pixels = intArrayOf(0, 0xff007fff.toInt(), 0x82ff2300.toInt())
        BubbleImageInput.putRgbRow(pixels, 1, 2, FloatBuffer.wrap(planes), 1, 4)
        assertArrayEquals(floatArrayOf(-1f, 0f, 1f, -1f, -1f, 127 / 255f, 35 / 255f, -1f, -1f, 1f, 0f, -1f), planes, 0f)
    }
}
