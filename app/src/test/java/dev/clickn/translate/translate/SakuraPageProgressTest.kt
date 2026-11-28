package dev.clickn.translate.translate

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SakuraPageProgressTest {
    @Test
    fun aBlankRegionPreservesContextOnEitherSideAndTheOriginalIndexes() {
        val groups = sakuraPageGroups(listOf(" ", "一", "二", "　", "三", "四", ""), 100, String::length)
        assertEquals(
            listOf(SakuraContextGroup(1, listOf("一", "二")), SakuraContextGroup(4, listOf("三", "四"))),
            groups,
        )
    }

    @Test
    fun cancellingFromTheFirstUpdateStopsTheGroupBeforeTheNextRow() {
        val owner = Job()
        val received = mutableListOf<Int>()
        val progress = SakuraPageProgress(3, owner) { update ->
            received += update.index
            owner.cancel()
        }
        val failure = runCatching {
            for (i in 0..2) progress.accept(BatchTranslationUpdate(i, i.toString()))
        }.exceptionOrNull()
        assertTrue(failure is CancellationException)
        assertEquals(listOf(0), received)
        assertEquals(listOf("0", null, null), progress.results)
    }
}
