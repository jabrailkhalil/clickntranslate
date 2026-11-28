package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeGlossaryTerm
import dev.clickn.translate.data.RuntimeTranslationPromptContext
import org.junit.Assert.assertEquals
import org.junit.Test

class SakuraReferenceLineTest {
    @Test fun unicodeLineSeparatorsInTheGlossaryStayInsideTheSameReference() {
        val ctx = RuntimeTranslationPromptContext(glossary = listOf(RuntimeGlossaryTerm("A\u2028B", "C\u2029D")))
        val text = SakuraPromptPolicy.build("source", ctx)
        assertEquals(listOf(SakuraPromptPolicy.GLOSSARY_HEADER, "A B->C D", SakuraPromptPolicy.GLOSSARY_INSTRUCTION + "source"), text.lines())
    }
}
