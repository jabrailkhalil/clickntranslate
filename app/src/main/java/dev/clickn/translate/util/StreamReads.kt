package dev.clickn.translate.util

import java.io.InputStream

/** Some document providers transiently return zero from a nonempty bulk read. Make progress or reach EOF. */
internal fun InputStream.readChunk(buffer: ByteArray): Int {
    require(buffer.isNotEmpty())
    val count = read(buffer)
    if (count != 0) return count
    val next = read()
    if (next < 0) return -1
    buffer[0] = next.toByte()
    return 1
}
