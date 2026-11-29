package dev.clickn.translate.overlay
import dev.clickn.translate.data.Languages
import org.junit.Assert.*
import org.junit.Test

class QuickLanguagePairTest {
    @Test fun pickingSourceAdvancesAndInvalidDestinationCannotOverridePair() {
        val pair = QuickLanguagePair("ar", "en")
        assertNull(pair.accept("EN"))
        val switched = requireNotNull(pair.accept("ja"))
        assertEquals(QuickLanguagePair("ja", "en", LanguageSlot.TARGET), switched)
        assertNull(switched.accept(Languages.AUTO.code))
        assertNull(switched.accept("JA"))
        assertEquals(QuickLanguagePair("ja", "ar", LanguageSlot.TARGET), switched.accept("ar"))
    }
    @Test fun detectionRemainsASourceOption() {
        val state = QuickLanguagePair("ru", "en").accept(Languages.AUTO.code)
        assertEquals(Languages.AUTO.code, state?.source)
        assertEquals("en", state?.target)
    }
}
