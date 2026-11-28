package dev.clickn.translate.translate

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class StructuredJsonFieldIdentityTest {
    private val json = Json { isLenient = true }

    @Test
    fun contradictoryRepeatedFieldsCannotOverwriteAnEarlierTranslation() {
        val responses = listOf(
            """{"translations":[{"id":1,"translation":"A","translation":"B"}]}""",
            """{"translations":[{"id":1,"translat\u0069on":"A","translation":"B"}]}""",
            """{translations:[{id:1,translation:"A",translation:"B"}]}""",
            """{"translations":[{"id":99,"id":1,"translation":"A"}]}""",
        )
        for (response in responses) {
            val result = StructuredBatchResponseParser.parse(response, listOf(0), json)
            assertFalse(response, result.batchComplete)
            assertTrue(result.translationsByIndex.isEmpty())
        }
    }

    @Test
    fun punctuationAndFieldNamesInsideTheTranslationStayLiteral() {
        val raw = """A provider wrote "Example: {"translations":[{"id":1,"translation":"\"id\": 42, { }"},{"id":2,"translation":"B"}]}"""
        val result = StructuredBatchResponseParser.parse(raw, listOf(0, 1), json)
        assertTrue(result.batchComplete)
        assertEquals(mapOf(0 to "\"id\": 42, { }", 1 to "B"), result.translationsByIndex)
    }
}
