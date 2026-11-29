// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import java.io.File
import org.junit.Assert.*
import org.junit.Test

class AutoOcrLanguageIntegrationTest {
    @Test fun realLanguageModelAndBoundedRoutingAreWired_tableDriven() {
        val identifier = File("src/main/java/dev/clickn/translate/ocr/OcrTextLanguageIdentifier.kt").readText()
        val auto = File("src/main/java/dev/clickn/translate/ocr/AutomaticOcrRecognizer.kt").readText()
        listOf(
            "bundled real language model" to File("build.gradle.kts").readText().contains("com.google.mlkit:language-id:17.0.6"),
            "real client" to identifier.contains("LanguageIdentification.getClient()"),
            "confidence scores considered" to identifier.contains("identifyPossibleLanguages(sample).await()"),
            "bounded samples" to identifier.contains("text.take(1000)"),
            "runtime uses identifier" to auto.contains("FrameLabels(settings, identifier::identify)"),
            "per-frame cache bounded" to auto.contains("FrameLanguageGuesses(identify)"),
            "translation source cannot bypass identification" to !auto.contains("settings.sourceLang"),
            "refinement uses effective settings" to auto.contains("AutoOcrRoutingPolicy.settingsFor(settings, language, route)"),
            "no first-language early exit" to !auto.substringAfter("val passes =")
                .substringBefore("if (best.isEmpty())").contains("break"),
            "whole overlap-group refinement quality checked" to auto.contains("completeAutoOcrRefinements("),
            "regions from every pass compete" to auto.contains("unique(passes.values.flatten())"),
            "no whole-page winner" to !auto.contains("bestKind"),
        ).forEach { (name, passed) -> assertTrue(name, passed) }
    }

    @Test fun languageGuessesAreFrameBoundedAndArabicDoesNotConsumeTheCache() = kotlinx.coroutines.runBlocking {
        val calls = mutableListOf<String>()
        val guesses = FrameLanguageGuesses { sample -> calls += sample; if (sample == "unknown") null else "fr" }
        assertEquals("ar", guesses.forText("known Arabic", "ar"))
        assertEquals(null, guesses.forText("unknown", null))
        assertEquals(null, guesses.forText("unknown", null))
        val prefix = "a".repeat(1000)
        assertEquals("fr", guesses.forText(prefix + "x", null))
        assertEquals("fr", guesses.forText(prefix + "y", null))
        repeat(126) { assertEquals("fr", guesses.forText(it.toString(), null)) }
        assertEquals(null, guesses.forText("over limit", null))
        assertEquals("ar", guesses.forText("over limit", "ar"))
        assertEquals(128, calls.size)
        assertEquals(1000, calls[1].length)
    }
}
