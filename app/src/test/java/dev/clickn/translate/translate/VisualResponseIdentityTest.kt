package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationVisualContext
import dev.clickn.translate.data.RuntimeVisualTextItem
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VisualResponseIdentityTest {
    private val visual = RuntimeTranslationVisualContext(
        "image/jpeg", "", 100, 200, 0, "frame",
        listOf(RuntimeVisualTextItem(2, "left", 0, 0, 300, 300), RuntimeVisualTextItem(4, "right", 500, 0, 800, 300)),
        false,
    )

    private fun response(result: String, value: String, order: String = "2,4"): String =
        """{"ordered_ids":[$order],"ocr_corrections":[],"translations":[{"id":$result,"translation":"$value"}]}"""

    @Test
    fun separateRowsCanOnlyClaimIdsFromThisFrameButTheCombinedParagraphCanOwnAnId() {
        val combined = visual.copy(combineIntoSingleOutput = true)
        val row = response("1", "paragraph")
        assertFalse(VisualTranslationResponsePolicy.validateAndNormalize(row, visual, listOf(0), Json).complete)
        assertTrue(VisualTranslationResponsePolicy.validateAndNormalize(row, combined, listOf(0), Json).complete)
        assertFalse(VisualTranslationResponsePolicy.validateAndNormalize(response("0", "out"), combined, listOf(-1), Json).complete)
        assertFalse(VisualTranslationResponsePolicy.validateAndNormalize(
            response("-2147483648", "out"), combined, listOf(Int.MAX_VALUE), Json,
        ).complete)
    }

    @Test
    fun competingTranslationsOrReadingOrdersDoNotApplyCorrectionsOrEnterTheCache() {
        val first = response("2", "one")
        val validRepeat = VisualTranslationResponsePolicy.validateAndNormalize("$first\n$first", visual, listOf(1), Json)
        assertTrue(validRepeat.complete)
        for (second in listOf(response("2", "two"), response("2", "one", "4,2"))) {
            val result = VisualTranslationResponsePolicy.validateAndNormalize("$first\n$second", visual, listOf(1), Json)
            assertFalse(result.complete)
            assertEquals(null, result.normalizedPayload)
            assertTrue(result.orderedIds.isEmpty())
            assertTrue(result.ocrCorrections.isEmpty())
        }
    }

    @Test
    fun duplicateNamesAndDuplicateVisualIdsCannotSilentlyOverwriteText() {
        val duplicate = response("2", "first").replace("\"first\"", "\"first\",\"translat\\u0069on\":\"second\"")
        assertFalse(VisualTranslationResponsePolicy.validateAndNormalize(duplicate, visual, listOf(1), Json).complete)
        val frame = visual.copy(items = visual.items + visual.items.last())
        assertFalse(VisualTranslationResponsePolicy.validateAndNormalize(response("2", "same"), frame, listOf(1), Json).complete)
    }
}
