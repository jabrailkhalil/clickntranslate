package dev.clickn.translate.download

import org.junit.Assert.*
import org.junit.Test

class PendingModelDownloadTest {
    @Test fun secondTapCannotReplaceADownloadOrStartItTwice() {
        val pending = PendingModelDownload()
        val started = mutableListOf<String>()
        assertTrue(pending.offer { started.add("Paddle") })
        assertFalse(pending.offer { started.add("Tesseract") })
        assertTrue(started.isEmpty())
        pending.release()?.invoke()
        assertNull(pending.release())
        assertEquals(listOf("Paddle"), started)
        assertTrue(pending.offer { started.add("ML Kit") })
        pending.release()?.invoke()
        assertEquals(listOf("Paddle", "ML Kit"), started)
    }
}
