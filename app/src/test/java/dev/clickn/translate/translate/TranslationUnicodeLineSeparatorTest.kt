package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class TranslationUnicodeLineSeparatorTest {
    @Test fun copiedParagraphBreaksAndNonBmpWordsAreHandledAsWholeCodePoints() {
        assertEquals("hello world", FloatingWindowSingleLineTextPolicy.normalize("hello\u2029world"))
        assertEquals("実際の授業", FloatingWindowSingleLineTextPolicy.normalize("実際\u2028の授業"))
        assertEquals("𐐀 𐐁", FloatingWindowSingleLineTextPolicy.normalize("𐐀\n𐐁"))
    }
}
