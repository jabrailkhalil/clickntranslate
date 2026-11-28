package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class TranslationGeometryRangeTest {
    @Test fun coordinateDifferencesAndProductsKeepTheirRange() {
        val huge = DialogueGeometry(Int.MIN_VALUE, Int.MIN_VALUE, Int.MAX_VALUE, Int.MAX_VALUE)
        assertEquals(Long.MAX_VALUE, huge.area)
        assertEquals(24L, huge.intersectionArea(DialogueGeometry(-4, -3, 0, 3)))
        assertEquals(4_294_967_295L, DialogueGeometry(Int.MIN_VALUE, 0, Int.MAX_VALUE, 1).area)
    }
}
