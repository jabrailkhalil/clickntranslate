package dev.clickn.translate.ocr

import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class TencentScreenReplyTest {
    @Test fun handlesBothGeometriesAndKeepsCoordinatesInsideTheSource() {
        val raw = """{"Response":{"Language":"ar","TextDetections":[{"DetectedText":"مَلَك","Polygon":[{"X":-2,"Y":3},{"X":18,"Y":14},{"X":0}],"Confidence":113},{"DetectedText":"second","Confidence":-3,"ItemPolygon":{"X":7,"Y":4,"Width":2147483647,"Height":9}},{"DetectedText":"third"}]}}"""
        val lines = tencentScreenLines(raw, Json, false, 24, 18)
        assertEquals(listOf(TencentLineBox(0,3,18,14), TencentLineBox(7,4,24,13), TencentLineBox(0,12,24,18)), lines.map { it.box })
        assertEquals(listOf(1f,0f,1f),lines.map { it.score })
        assertTrue(lines.all { it.language == "ar" })
        assertEquals("مَلَك", lines.first().text)
    }

    @Test fun groupsOnlyFullyIdentifiedParagraphsAndRetainsIndependentPageOrder() {
        fun row(text: String, x: Int, w: Int, group: String) = """{"DetectedText":"$text","ItemPolygon":{"X":$x,"Y":2,"Width":$w,"Height":4},"AdvancedInfo":$group}"""
        val paragraph = """{"Parag":{"ParagNo":3}}"""
        val items = listOf(row("World",15,5,paragraph), row("Hello",0,10,paragraph), row("H",1,2,paragraph)).joinToString(",")
        val second = row("new page",0,12,paragraph)
        val raw = """{"Response":{"Response":[{"TextDetections":[$items]},{"TextDetections":[$second]}]}}"""
        assertEquals(listOf("Hello World","new page"), tencentScreenLines(raw,Json,true,40,20).map { it.text })
        val extra = row("ungrouped",23,1,"null")
        val missing = """{"Response":{"TextDetections":[$items,$extra]}}"""
        assertEquals(4,tencentScreenLines(missing, Json, true, 40, 20).size)
    }

    @Test fun rotatedCorrectionBoxIsNeverDrawnOnUnrotatedPixels() {
        val raw = """{"Response":{"Angle":90,"TextDetections":[{"DetectedText":"x","ItemPolygon":{"X":3,"Y":7,"Width":2,"Height":4}}]}}"""
        assertEquals(TencentLineBox(0,0,20,30),tencentScreenLines(raw,Json,false,20,30).single().box)
        val err = runCatching { tencentScreenLines("""{"Response":{"Error":{"Code":"Blocked","Message":"fixture"}}}""",Json,false,20,30) }.exceptionOrNull()
        assertTrue(err?.message.orEmpty().contains("Blocked"))
    }
}
