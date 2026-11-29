package dev.clickn.translate.translate

import android.content.Intent
import org.junit.Assert.*
import org.junit.Test

class ProcessTextInputBoundaryTest {
    @Test fun boundsCheckPrecedesSerialization() {
        val large = object : CharSequence {
            override val length = PROCESS_TEXT_MAX_LENGTH + 1
            override fun get(index: Int): Char = error("read past limit")
            override fun subSequence(startIndex: Int, endIndex: Int): CharSequence = error("read past limit")
            override fun toString(): String = error("copied oversized selection")
        }
        assertEquals(ProcessTextInput.TooLong, processTextInput(Intent.ACTION_PROCESS_TEXT, null, { large }) { false })
        val limit = "a".repeat(PROCESS_TEXT_MAX_LENGTH)
        assertEquals(ProcessTextInput.Selection(limit, false), processTextInput(Intent.ACTION_PROCESS_TEXT, null, { limit }) { false })
    }

    @Test fun invalidForeignParcelAndUnsupportedMimeFinishQuietly() {
        assertEquals(ProcessTextInput.Unsupported,
            processTextInput(Intent.ACTION_PROCESS_TEXT, null, { throw IllegalStateException("foreign parcel") }) { false })
        assertEquals(ProcessTextInput.Unsupported,
            processTextInput(Intent.ACTION_SEND, "image/png", { error("unexpected read") }) { error("unexpected read") })
        assertEquals(ProcessTextInput.Selection("hola", true),
            processTextInput(Intent.ACTION_SEND, "text/plain", { "hola" }) { error("shares are read-only") })
    }
}
