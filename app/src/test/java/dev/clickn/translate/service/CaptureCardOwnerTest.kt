package dev.clickn.translate.service

import org.junit.Assert.*
import org.junit.Test

class CaptureCardOwnerTest {
    @Test fun reusedCardsAndDismissalNeverAcceptPreviousOcrOrDictionaryCompletion() {
        val panel = CaptureCardOwner()
        panel.show(5210)
        panel.show(5211)
        assertFalse(panel.accepts(5210))
        assertTrue(panel.accepts(5211))
        panel.close()
        assertFalse(panel.accepts(5211))
        panel.show(5441)
        assertFalse(panel.accepts(5211))
        assertTrue(panel.accepts(5441))
    }
}
