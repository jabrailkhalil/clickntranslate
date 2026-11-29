package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class BallPointerTest {
    @Test fun draggingUsesTheInitialTouchAndNeverJumpsBackOnTheSecondMove() {
        val pointer = BallPointer(12f)
        pointer.press(40f, 60f, 110, 227)
        assertNull(pointer.move(47f, 61f))
        assertEquals(125 to 230, pointer.move(55f, 63f))
        assertEquals(126 to 231, pointer.move(56f, 64f))
        assertEquals(BallPointer.State.DRAG, pointer.take())
        assertNull(pointer.move(199f, 800f))
        assertEquals(110 to 227, pointer.origin)
    }
    @Test fun menuCannotBeFollowedByASecondActionOrDraggedBehindItsWindow() {
        val pointer = BallPointer(12f)
        pointer.press(0f,0f,90,80)
        assertTrue(pointer.hold())
        assertFalse(pointer.hold())
        assertNull(pointer.move(80f,70f))
        assertEquals(BallPointer.State.MENU, pointer.take())
        assertEquals(BallPointer.State.IDLE, pointer.take())
        pointer.press(8f,1f,0,0)
        assertEquals(BallPointer.State.PRESS, pointer.take())
        assertFalse(pointer.hold())
    }
}
