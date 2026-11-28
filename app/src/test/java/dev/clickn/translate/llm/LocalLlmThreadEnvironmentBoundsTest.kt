package dev.clickn.translate.llm

import org.junit.Assert.assertEquals
import org.junit.Test

class LocalLlmThreadEnvironmentBoundsTest {
    @Test
    fun directConfigurationCannotSendZeroOrExcessiveCountsToNativeCode() {
        val low = LocalLlmThreadPolicy.nativeEnvironment(LocalLlmThreadConfig(0, -1))
        val high = LocalLlmThreadPolicy.nativeEnvironment(LocalLlmThreadConfig(Int.MAX_VALUE, 3))
        assertEquals("1", low[LocalLlmThreadPolicy.PROMPT_THREADS_ENV])
        assertEquals("1", low[LocalLlmThreadPolicy.GENERATION_THREADS_ENV])
        assertEquals("3", high[LocalLlmThreadPolicy.GENERATION_THREADS_ENV])
    }
}
