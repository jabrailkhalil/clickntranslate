package dev.clickn.translate.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MenuOrderDragTest {
    val items = listOf("a", "b", "c", "d")

    @Test
    fun previewMatchesTheDropAtEitherEnd() {
        val drag = MenuOrderDrag(items, 62.5f)
        drag.begin(1)
        drag.move(2000f)
        assertEquals(listOf(0f, 0f, -62.5f, -62.5f), items.indices.map(drag::neighbourOffset))
        assertEquals(listOf("a", "c", "d", "b"), drag.finish())
        assertNull(drag.finish())
        drag.begin(2)
        drag.move(-2000f)
        assertEquals(listOf(62.5f, 62.5f, 0f, 0f), items.indices.map(drag::neighbourOffset))
        assertEquals(listOf("c", "a", "b", "d"), drag.finish())
        assertEquals(listOf("a", "b", "c", "d"), items)
    }

    @Test
    fun shortAndCancelledDragsDoNotReorder() {
        val drag = MenuOrderDrag(items, 60f)
        drag.begin(2)
        drag.move(29f)
        assertNull(drag.finish())
        drag.begin(0)
        drag.move(90f)
        drag.reset()
        assertNull(drag.finish())
        assertEquals(0f, drag.distance, 0f)
        assertEquals(-1, drag.active)
    }
}
