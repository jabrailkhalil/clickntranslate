package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class SakuraRetryIndexBoundsTest {
    @Test fun aMalformedRangeNeverPublishesWrappedNegativeIndexes() {
        val group = SakuraContextGroup(Int.MAX_VALUE - 1, listOf("a", "b", "c", "d"))
        val plan = SakuraRetryPlanPolicy.structuralFailure(group, SakuraRetryStage.INITIAL, true)
        assertEquals(emptyList<SakuraContextGroup>(), plan.salvageGroups)
        assertEquals(listOf(Int.MAX_VALUE - 1, Int.MAX_VALUE), plan.isolatedIndexes)
    }
}
