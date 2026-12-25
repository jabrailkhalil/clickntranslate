package dev.clickn.translate.overlay

import dev.clickn.translate.util.TapGesture
import org.junit.Assert.*
import org.junit.Test

class ReadingTapTest {
    @Test fun tapDoesNotSwallowLongPressReturnedDragOrExtraPointer() {
        val tap = TapGesture(8f, 400)
        tap.begin(10f, 11f, 100)
        assertTrue(tap.end(13f, 7f, 499))
        assertFalse(tap.end(13f, 7f, 499))
        tap.begin(10f, 11f, 100)
        assertFalse(tap.end(10f, 11f, 500))
        tap.begin(10f,11f,100)
        tap.move(19f,11f)
        assertFalse(tap.end(10f,11f,140))
        tap.begin(10f,11f,100)
        tap.cancel()
        assertFalse(tap.end(10f,11f,140))
        tap.begin(10f,11f,100)
        assertFalse(tap.end(25f,20f,140))
    }
}
