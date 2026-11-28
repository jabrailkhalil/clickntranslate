package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test

class LanguageIdentificationSampleTest {
    @Test fun skipsSparseCapturesAndRetainsSupplementaryLetters() {
        assertNull(languageIdentificationSample("99 • !"))
        assertNull(languageIdentificationSample("١A١"))
        assertEquals("𠀀𠀁",languageIdentificationSample("𠀀𠀁"))
        assertEquals("مَلَك",languageIdentificationSample("مَلَك"))
    }

    @Test fun boundsTheModelInputWithoutSplittingPairs() {
        val prefix = "a".repeat(999)
        assertEquals(prefix,languageIdentificationSample(prefix + "𠀀z"))
        val intact = "b".repeat(998) + "𠀀"
        assertEquals(intact,languageIdentificationSample(intact + "end"))
        assertNull(languageIdentificationSample(" ".repeat(1000) + "readable"))
    }
}
