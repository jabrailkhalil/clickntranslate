package dev.clickn.translate.tts

import org.junit.Assert.*
import org.junit.Test

class CatalogTypographyTest {
    @Test fun searchesAcceptAsciiParenthesesAndNonbreakingSpaceWithoutChangingServiceIds() {
        val result = searchMiniMaxSystemVoices("cantonese_professionalhost(f)")
        assertEquals("Cantonese_ProfessionalHost（F)", result.single().voiceId)
        assertEquals(searchMiniMaxSystemVoices("英文 sweet girl"), searchMiniMaxSystemVoices("英文\u00a0sweet\u2003girl"))
    }
}
