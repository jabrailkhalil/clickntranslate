package dev.clickn.translate.llm

import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LlamaMultiSequenceOutputTest {
    @Test
    fun nativeRowsHaveExactlyOneRealStringPerRequestedPrompt() {
        val outputs = arrayOf<String?>("first", "", LlamaMultiSequence.TOKEN_LIMIT_SENTINEL)
        assertEquals(outputs.toList(), LlamaMultiSequence.checkedOutputs(outputs, 3))
        assertNull(LlamaMultiSequence.checkedOutputs(arrayOf("first", null), 2))
        assertNull(LlamaMultiSequence.checkedOutputs(arrayOf("only"), 2))
        assertNull(LlamaMultiSequence.checkedOutputs(arrayOf("one", "extra"), 1))
        assertNull(LlamaMultiSequence.checkedOutputs(null, 1))
    }

    @Test
    fun malformedPerSequenceBudgetsReturnBeforeInvokingJni() = runBlocking {
        val p = listOf("one", "two")
        assertNull(LlamaMultiSequence.generateWithMetrics(p, listOf(16)))
        assertNull(LlamaMultiSequence.generateWithMetrics(p, listOf(16, 0)))
        assertNull(LlamaMultiSequence.generateWithMetrics(p, listOf(16, 32), listOf(-1, 0)))
        assertNull(LlamaMultiSequence.generateWithMetrics(listOf(" ", "two"), listOf(16, 32)))
        assertNull(LlamaMultiSequence.generate(List(9) { "prompt" }, 64))
    }
}
