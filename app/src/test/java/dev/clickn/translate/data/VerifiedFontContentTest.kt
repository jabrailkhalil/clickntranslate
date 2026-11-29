package dev.clickn.translate.data

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.util.concurrent.CancellationException
import org.junit.Assert.*
import org.junit.Test

class VerifiedFontContentTest {
    @Test fun providerReadsGiveTheFileAnIdenticalFingerprintWithOrWithoutCopying() {
        val bytes = "abc".toByteArray()
        val out = ByteArrayOutputStream()
        val copied = copyFontContent(ByteArrayInputStream(bytes), out, bytes.size.toLong())
        assertArrayEquals(bytes, out.toByteArray())
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", copied.sha256)
        assertEquals(copied, copyFontContent(ByteArrayInputStream(bytes), null, 3))
        assertThrows(IllegalArgumentException::class.java) { copyFontContent(ByteArrayInputStream(bytes), null, 2) }
    }

    @Test fun cancellationStopsReadingBeforeTheNextBlock() {
        val input = ByteArrayInputStream(ByteArray(32768))
        var reads = 0
        assertThrows(CancellationException::class.java) {
            copyFontContent(input, null, 32768) { if (++reads == 2) throw CancellationException() }
        }
        assertEquals(32768 - DEFAULT_BUFFER_SIZE, input.available())
    }
}
