package dev.clickn.translate.translate

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class YoudaoPictureProtocolTest {
    @Test
    fun regionBoundsIntersectTheOriginalScreenshotWithoutOverflow() {
        val empty = IntRect(0, 0, 0, 0)
        val cases = mapOf(
            "5,7,20,30" to IntRect(5, 7, 25, 37),
            "-10,-5,20,15" to IntRect(0, 0, 10, 10),
            "290,190,2147483647,20" to IntRect(290, 190, 300, 200),
            "2147483647,1,1,4" to empty,
            "1,4,-5,30" to empty,
            "1,X,2,3,4" to empty,
            "" to empty,
        )
        for ((wire, expected) in cases) assertEquals(wire, expected, YoudaoPictureProtocol.bounds(wire, 300, 200))
    }

    @Test
    fun wireLanguagePreservesChineseScriptForSavedRegionAndScriptTags() {
        for (tag in listOf("zh", "zh-CN", "zh-Hans", "zh-CHS", "zh_Hans_CN", "zh-SG")) {
            assertEquals(tag, "zh-CHS", YoudaoPictureProtocol.language(tag))
        }
        for (tag in listOf("zh-TW", "zh-Hant", "zh-Hant-TW", "zh-CHT", "zh_HK", "zh-MO")) {
            assertEquals(tag, "zh-CHT", YoudaoPictureProtocol.language(tag))
        }
        assertEquals("pt", YoudaoPictureProtocol.language("pt-BR"))
        assertEquals("ru", YoudaoPictureProtocol.language(" RU_ru "))
        assertEquals("auto", YoudaoPictureProtocol.language("unsupported"))
    }

    @Test
    fun errorDetailsDoNotIncludeTheSubmittedPictureOrCredentials() {
        val raw = """{"appKey":"test-key","q":"screenshot","sign":"first\"last","msg":"provider detail"}"""
        val safe = YoudaoPictureProtocol.diagnostic(raw)
        for (value in listOf("test-key", "screenshot", "first", "last")) assertFalse(safe, safe.contains(value))
        assertTrue(safe, safe.contains("provider detail"))
        val truncated = YoudaoPictureProtocol.diagnostic("""{"q":"""" + "imagebytes".repeat(1000))
        assertFalse(truncated, truncated.contains("imagebytes"))
    }
}
