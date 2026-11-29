package dev.clickn.translate.overlay
import org.junit.Assert.*
import org.junit.Test
class CorrectionInputTest {
    @Test fun firstInvalidFieldFollowsTheVisualOrder() {
        assertEquals(CorrectionInput.SOURCE, missingCorrectionInput(" ", "", true, "", ""))
        assertEquals(CorrectionInput.TRANSLATION, missingCorrectionInput("عَلَم", "", true, "", ""))
        assertEquals(CorrectionInput.TERM, missingCorrectionInput("a", "b", true, "\n", ""))
        assertEquals(CorrectionInput.MEANING, missingCorrectionInput("a", "b", true, "お茶", ""))
        assertNull(missingCorrectionInput("a", "b", false, "", ""))
        assertNull(missingCorrectionInput("a", "b", true, "お茶", "tea"))
    }
}
