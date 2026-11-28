package dev.clickn.translate.data

import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class SerializedCaptureOrientationTest {
    @Test fun persistedChoicesAcceptTheSameNamesAndSkipUnnecessaryModelCalls() {
        for (choice in CaptureContentOrientation.entries) {
            assertEquals(choice, Json.decodeFromString<CaptureContentOrientation>(Json.encodeToString(CaptureContentOrientation.serializer(), choice)))
            for ((width, height) in listOf(0 to 20, 20 to -2, 4 to 4, 37 to 19, 19 to 37)) {
                val expected = width > 0 && height > 0 && when (choice.name) {
                    "PORTRAIT" -> height <= width
                    "LANDSCAPE" -> width < height
                    else -> false
                }
                assertEquals(expected, choice.needsRotationEstimate(width, height))
            }
        }
    }
}
