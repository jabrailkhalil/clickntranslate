package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test

class PaddleAiStudioSparseRowsTest {
    @Test fun missingTextOrConfidenceDoesNotShiftLaterRows() {
        val raw = """{"ocrResults":{"prunedResult":{
            "rec_texts":[null,"first","second"],
            "rec_scores":[0.02,null,0.87],
            "rec_boxes":[[0,0,9,8],[11,12,25,27],[51,54,85,98]]
        }}}"""
        val blocks = parsePaddleAiStudioOcrBlocks(raw, 100)
        assertEquals(listOf("first","second"), blocks.map { it.text })
        assertEquals(1f, blocks[0].confidence)
        assertEquals(.87f, blocks[1].confidence)
    }

    @Test fun prettyJsonAndJsonLinesCanShareTheSameTransportStream() {
        val raw = """{
            "ocrResults":[{"text":"one"}]
        }
        {"ocrResults":[{"text":"two"}]}"""
        assertEquals(listOf("one","two"),parsePaddleAiStudioOcrBlocks(raw, 100).map { it.text })
        assertTrue(parsePaddleAiStudioOcrBlocks(" \n ", 100).isEmpty())
    }
    @Test fun credentialsStayOnTheJobsEndpointAndReturnIdsRemainOnePathSegment() {
        val url = java.net.URI(paddleAiStudioJobResultUrl(" a/b?c#d "))
        assertEquals("paddleocr.aistudio-app.com", url.host)
        assertEquals("/api/v2/ocr/jobs/a%2Fb%3Fc%23d", url.rawPath)
        assertNull(url.rawQuery)
        assertNull(url.fragment)
        assertThrows(IllegalArgumentException::class.java) { paddleAiStudioJobResultUrl("..") }
    }

    @Test fun scalarAliasesRetainNonfiniteConfidenceFallback() {
        val raw = """{"data":{"results":[{"words":" example ","confidences":"1e400"}]}}"""
        val only = parsePaddleAiStudioOcrBlocks(raw, 27).single()
        assertEquals("example", only.text)
        assertEquals(1f, only.confidence)
    }
}
