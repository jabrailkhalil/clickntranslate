package dev.clickn.translate.ui

import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.download.ModelDownloadSpec
import dev.clickn.translate.llm.LlmModelKind
import org.junit.Assert.*
import org.junit.Test

class EditorModelCardsTest {
    @Test fun switchingWhileOldDownloadFinishesKeepsReadinessAndStatusBoundToTheOriginalCard() {
        val cards = EditorModelCards(mutableMapOf())
        val specs = PaddleModelVersion.entries.map(ModelDownloadSpec::paddle) + LlmModelKind.entries.map(ModelDownloadSpec::llm)
        for ((index, previous) in specs.withIndex()) {
            val selected = specs[(index + 1) % specs.size]
            cards.update(previous, "Old package", true)
            cards.update(selected, "Not downloaded", false)
            cards.progress(previous, "Downloaded 1 MB")
            assertTrue(cards[previous].ready)
            assertEquals("Not downloaded", cards[selected].status)
            cards.update(previous, "Removed", false)
            assertFalse(cards[selected].ready)
            assertEquals("Not downloaded", cards[selected].status)
        }
    }
}