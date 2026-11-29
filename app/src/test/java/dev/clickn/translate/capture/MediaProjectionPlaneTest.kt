package dev.clickn.translate.capture

import java.nio.ByteBuffer
import org.junit.Assert.*
import org.junit.Test

class MediaProjectionPlaneTest {
    @Test fun oddRowPaddingAndNonzeroStartingOffsetsDoNotShiftPixels() {
        val image = ByteBuffer.wrap(byteArrayOf(99, 1,2,3,4,5,6,7,8,0, 9,10,11,12,13,14,15,16))
        image.position(1)
        val result = mediaProjectionRgbaPixels(image, 2, 2, 9, 4)
        assertArrayEquals((1..16).map(Int::toByte).toByteArray(), ByteArray(result.remaining()).also { result.get(it) })
        assertEquals(1, image.position())
    }

    @Test fun ignoresPerPixelPaddingAndRejectsTruncatedSource() {
        val image = ByteBuffer.wrap(byteArrayOf(1,2,3,4,0, 5,6,7,8,0,0, 9,10,11,12,0, 13,14,15,16))
        val result = mediaProjectionRgbaPixels(image, 2, 2, 11, 5)
        assertArrayEquals((1..16).map(Int::toByte).toByteArray(), ByteArray(result.remaining()).also { result.get(it) })
        image.limit(image.capacity()-1)
        assertThrows(IllegalArgumentException::class.java) { mediaProjectionRgbaPixels(image, 2, 2, 11, 5) }
    }

    @Test fun tightPlaneUsesTheBoundedOriginalStorage() {
        val source = ByteBuffer.allocate(11).apply { position(2) }
        val pixels = mediaProjectionRgbaPixels(source, 2, 1, 8, 4)
        assertEquals(8, pixels.remaining())
        source.put(2, 7)
        assertEquals(7, pixels.get(0).toInt())
    }
}
