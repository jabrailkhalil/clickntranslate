package dev.clickn.translate.tts

import org.junit.Assert.*
import org.junit.Test

class SpeechWireBoundariesTest {
    @Test fun customGatewayQueryAndFragmentStayOutsideThePath() {
        assertEquals("https://sample.test/g/api/tts?lang=en#v", ttsEndpointUrlOrNull("https://sample.test/g?lang=en#v"))
        assertEquals("https://sample.test/api/tts?key=local", ttsEndpointUrlOrNull("https://sample.test/api/tts?key=local"))
    }

    @Test fun autoVoiceRecognizesSupplementaryHanAndWidelyUsedScripts() {
        assertEquals("zh-CN", resolvedSpokenTtsLanguageTag("𠀀", "auto"))
        assertEquals("ja", resolvedSpokenTtsLanguageTag("日本かな", "auto"))
        assertEquals("el", resolvedSpokenTtsLanguageTag("Αθήνα", "auto"))
        assertEquals("th", resolvedSpokenTtsLanguageTag("ภาษา", "auto"))
        assertEquals("he", resolvedSpokenTtsLanguageTag("שלום", "auto"))
        assertEquals("hi", resolvedSpokenTtsLanguageTag("नमस्ते", "auto"))
        assertEquals("en", resolvedSpokenTtsLanguageTag("שלום", "en"))
        assertEquals("ab", normalizedTtsTextOrNull("ab🌍", 3))
    }

    @Test fun audioFormatsDoNotLeakAudioInObjectDiagnosticsOrParseErrors() {
        assertFalse(TtsAudioPayload(byteArrayOf(15, 20, 39), "audio/wav").toString().contains("15, 20"))
        val failure = runCatching { decodeMimoTtsPayload("<private voice recording>") }.exceptionOrNull()
        assertNotNull(failure)
        assertFalse(failure.toString().contains("private voice recording"))
        assertArrayEquals(byteArrayOf(-2, -36), decodeHexAudio(" f E\tD c "))
    }
}
