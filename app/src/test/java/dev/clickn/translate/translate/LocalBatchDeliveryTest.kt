package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class LocalBatchDeliveryTest {
    @Test fun overlappingCompletionsKeepTheFirstResultOfEachPosition() {
        val events = mutableListOf<BatchTranslationUpdate>()
        val delivery = LocalBatchDelivery(5, events::add)
        delivery.finish(2, null, -8)
        delivery.finish(listOf(0, 3, 2, 0), "cached", 4)
        delivery.finish(4, "first pass", 6)
        delivery.finish(listOf(1, 4), "second pass", 12)
        assertEquals(listOf("cached", "second pass", null, "cached", "first pass"), delivery.results)
        assertEquals(listOf(2, 0, 3, 4, 1), events.map { it.index })
        assertEquals(listOf(0L, 4L, 4L, 6L, 12L), events.map { it.elapsedMs })
    }
}
