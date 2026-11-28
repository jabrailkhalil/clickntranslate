package dev.clickn.translate.data

import org.junit.Assert.*
import org.junit.Test

class RequestTextDiagnosticsTest {
    @Test fun diagnosticsDoNotSerializeTextOrApplicationIdentity() {
        val term = RuntimeGlossaryTerm("private-entry", "private-result")
        val old = RuntimeDialogueTurn("private-message", "private-reply")
        val context = RuntimeTranslationPromptContext("private-application", listOf(term), listOf("private-line"), listOf(old))
        for (entry in listOf(term, old, context)) assertFalse(entry.toString().contains("private"))
        assertEquals("private-line", context.copy().currentPage.single())
    }
}
