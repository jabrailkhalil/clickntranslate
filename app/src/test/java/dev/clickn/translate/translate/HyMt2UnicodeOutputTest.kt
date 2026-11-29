package dev.clickn.translate.translate

import org.junit.Assert.*
import org.junit.Test

class HyMt2UnicodeOutputTest {
    @Test fun supplementaryIdeographIsNotAPunctuationOnlySource() {
        assertEquals(HyMt2OutputPolicy.Decision.Accept, HyMt2OutputPolicy.inspect("𠀀", "word", true))
        assertEquals(HyMt2OutputPolicy.Decision.Reject(HyMt2OutputPolicy.Reason.PUNCTUATION_SOURCE_EXPANSION),
            HyMt2OutputPolicy.inspect("。", "𠀀", true))
    }
}
