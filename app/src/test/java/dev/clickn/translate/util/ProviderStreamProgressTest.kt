package dev.clickn.translate.util

import java.io.ByteArrayInputStream
import java.io.InputStream
import org.junit.Assert.*
import org.junit.Test

class ProviderStreamProgressTest {
    @Test fun stalledBulkReadsPreserveNulAndUnsignedByteAndTerminate() {
        val content = ByteArrayInputStream(byteArrayOf(0, -1, 65))
        val provider = object : InputStream() {
            override fun read() = content.read()
            override fun read(buffer: ByteArray, offset: Int, length: Int) = 0
        }
        val buffer = ByteArray(8)
        val bytes = mutableListOf<Byte>()
        while (provider.readChunk(buffer) > 0) bytes += buffer[0]
        assertArrayEquals(byteArrayOf(0, -1, 65), bytes.toByteArray())
    }
}
