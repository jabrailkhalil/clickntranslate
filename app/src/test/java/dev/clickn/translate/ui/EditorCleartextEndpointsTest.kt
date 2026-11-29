package dev.clickn.translate.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class EditorCleartextEndpointsTest {
    @Test fun explicitSpellingAndOrderSurviveMixedEndpointsAndCanonicalIpv6() {
        val result = cleartextHostsWithLocalOcrUrls(
            hosts = listOf(" Studio.LAN ", "http://invalid/path", "[2001:DB8::1]", "studio.lan"),
            umiOcrBaseUrl = "http://STUDIO.lan:1234/ocr",
            lunaOcrBaseUrl = "https://private.example/ocr",
            ttsHttpBaseUrl = "http://[2001:db8:0:0:0:0:0:1]:80/tts",
            ttsMiniMaxBaseUrl = "http://tts.example/v1",
            ttsMimoBaseUrl = " http://MIMO.local:9000/ ",
            ttsVolcengineBaseUrl = "not a URL",
        )
        assertEquals(listOf("Studio.LAN", "2001:db8::1", "tts.example", "mimo.local"), result)
    }

    @Test fun draftAndEndpointReaderProduceTheSameRulesForEveryService() {
        val base = dev.clickn.translate.data.Settings(
            umiOcrBaseUrl = "http://one.example:1111", lunaOcrBaseUrl = "http://two.example",
            ttsHttpBaseUrl = "http://three.example", ttsMiniMaxBaseUrl = "http://four.example",
            ttsMimoBaseUrl = "http://five.example", ttsVolcengineBaseUrl = "http://six.example",
        )
        assertEquals(listOf("one.example", "two.example", "three.example", "four.example",
            "five.example", "six.example"), normalizeEditorDraft(base).cleartextAllowedHosts)
    }
}
