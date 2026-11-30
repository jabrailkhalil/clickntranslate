package dev.clickn.translate.ocr

import dev.clickn.translate.data.BaiduOcrEndpoint
import dev.clickn.translate.data.BaiduOcrLanguage
import org.junit.Assert.assertEquals
import org.junit.Test

class BaiduLanguageSettingsCompatibilityTest {
    @Test
    fun savedLanguageMenuAndRequestAgreeForEveryEndpoint() {
        val standardCodes = setOf("CHN_ENG", "ENG", "JAP", "KOR", "FRE", "SPA", "POR", "GER", "ITA", "RUS")

        for (endpoint in BaiduOcrEndpoint.entries) {
            for (saved in BaiduOcrLanguage.entries) {
                val expectedRequestCode = when (endpoint) {
                    BaiduOcrEndpoint.WEBIMAGE -> null
                    BaiduOcrEndpoint.ACCURATE_BASIC, BaiduOcrEndpoint.ACCURATE -> saved.code
                    BaiduOcrEndpoint.GENERAL_BASIC, BaiduOcrEndpoint.GENERAL ->
                        if (saved.code in standardCodes) saved.code else "CHN_ENG"
                }
                val label = "$endpoint / $saved"
                val effective = BaiduOcrLanguage.coerceForEndpoint(saved, endpoint)
                assertEquals(label, saved.code == expectedRequestCode, saved.supportedOn(endpoint))
                assertEquals(label, expectedRequestCode ?: "CHN_ENG", effective.code)
                assertEquals(label, expectedRequestCode, baiduLanguageTypeFor(endpoint, saved))
            }
        }
    }
}
