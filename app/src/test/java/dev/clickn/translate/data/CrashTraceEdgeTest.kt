package dev.clickn.translate.data

import java.io.ByteArrayInputStream
import org.junit.Assert.*
import org.junit.Test

class CrashTraceEdgeTest {
    @Test fun shortReadWithoutProgressFallsBackAndClosesTheTrace() {
        val source = object : ByteArrayInputStream("whole trace".toByteArray()) {
            var stalled = true
            var closed = false
            override fun read(b: ByteArray, start: Int, available: Int): Int {
                if (!stalled) return super.read(b, start, available)
                stalled = false
                return 0
            }
            override fun close() { closed = true }
        }
        assertEquals("whole trace", CrashRecorder.formatExitTraceForLog(source))
        assertTrue(source.closed)
    }

    @Test fun reportTimeSurvivesConcurrentAndLegacyFilenames() {
        assertEquals(1234L, CrashRecorder.crashTimestamp("1234-987654321.crash", 55L))
        assertEquals(1234L, CrashRecorder.crashTimestamp("1234.crash", 55L))
        assertEquals(55L, CrashRecorder.crashTimestamp("-10.crash", 55L))
    }

    @Test fun truncatedTextEndsOnACompleteUnicodeCharacter() {
        val prefix = "a".repeat(16383)
        val message = requireNotNull(CrashRecorder.formatExitTraceForLog((prefix + "🌍s").encodeToByteArray()))
        assertEquals(prefix + "\n<truncated 3 chars>", message)
    }
}
