package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Test

class EditorTokenLimitTest {
    @Test fun modelFormAndSliderAcceptTheSameTokenBoundaries() {
        for ((limit, expected) in listOf(EditorTokenLimit.CONTEXT to 512..4096, EditorTokenLimit.OUTPUT to 32..512)) {
            assertEquals(expected.first.toFloat()..expected.last.toFloat(), limit.sliderRange)
            for (input in listOf(Int.MIN_VALUE, expected.first, expected.first + 3, expected.last, Int.MAX_VALUE)) {
                assertEquals(input.coerceIn(expected), limit.bound(input))
            }
        }
        val saved = normalizeEditorDraft(Settings(localLlmContextSize = 7890, localLlmMaxNewTokens = 7, model = "unchanged"))
        assertEquals(4096, saved.localLlmContextSize)
        assertEquals(32, saved.localLlmMaxNewTokens)
        assertEquals("unchanged", saved.model)
    }
}
