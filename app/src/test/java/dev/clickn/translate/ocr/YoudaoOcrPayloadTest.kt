package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import java.io.IOException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test

class YoudaoOcrPayloadTest {
    @Test fun polygonAndFallbackBoxRetainCoordinatesEvenWhenRotatedOrNearTheIntegerLimit() {
        val response = """{"errorCode":0,"lanFrom":"auto","Result":{"regions":[{"lang":"ja","lines":[
            {"text":"a","boundingBox":"12,3,2,11,9,17,18,10"},
            {"text":"b","boundingBox":"2147483640,3,20,6"}]},{"lines":[{"text":"c","boundingBox":"1,oops,2,3,4"}]}]}}"""
        val lines = YoudaoOcrEngine.parseLines(Json.parseToJsonElement(response).jsonObject)
        assertEquals(listOf("a","b","c"), lines.map { it.text })
        assertEquals(listOf("ja","ja","auto"), lines.map { it.language })
        assertEquals(listOf(IntRect(2,3,18,17), IntRect(2147483640,3,Int.MAX_VALUE,9), IntRect(0,0,0,0)), lines.map { it.bounds })
    }

    @Test fun signatureMatchesShortAndTruncatedWireInputs() {
        assertEquals("c388d5735fe8afa06d33e93ccd95ea620d1073b88d72d7725c593c5cb244c46c",
            YoudaoOcrEngine.youdaoV3Sign("app","secret","hello","nonce","123"))
        assertEquals("eb2a4d6c18d27165e91168dfe6a73d6f4601ca168bd8cee209fc1c185ff41930",
            YoudaoOcrEngine.youdaoV3Sign("app","secret","abcdefghijklmnopqrstuvwxyz","nonce","123"))
    }

    @Test fun serviceErrorsDoNotEchoScreenOrCredentials() {
        val reply = Json.parseToJsonElement("""{"errorCode":"411","appKey":"test app key","img":"private screen"}""").jsonObject
        val failure = assertThrows(IOException::class.java) { YoudaoOcrEngine.parseLines(reply) }
        assertEquals("Youdao OCR errorCode=411", failure.message)
    }
}
