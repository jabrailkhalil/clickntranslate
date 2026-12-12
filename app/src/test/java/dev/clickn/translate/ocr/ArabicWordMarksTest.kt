package dev.clickn.translate.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ArabicWordMarksTest {
    private fun reading(word: String, score: Float = .93f) = PaddleRecognitionCandidate(
        word, score, PaddleCropOrientation.ORIGINAL, ctcTokens = word.reversed().mapIndexed { i, c ->
            PaddleCtcToken(c.toString(), i, score)
        })

    @Test fun acceptsOnlyAnAdditionalVowelOnAPreviouslyUnmarkedLetter() {
        assertEquals("مَلَك", ArabicWordMarks.addition("مَلك", reading("مَلَك")))
        assertEquals("كُتِبَ", ArabicWordMarks.addition("كتِبَ", reading("كُتِبَ")))
        assertNull(ArabicWordMarks.addition("عِلم", reading("عَلَم")))
        assertNull(ArabicWordMarks.addition("مَلك", reading("مَلَك", .35f)))
        assertNull(ArabicWordMarks.addition("قلمًا", reading("قلمًَا")))
        assertNull(ArabicWordMarks.addition("مَلك", reading("مَلَكٌ")))
    }

    @Test fun aDetachedShaddaMustMatchTheExistingWordAndPreserveUnclippedEndings() {
        fun result(a: String, b: String, cut: Boolean = false, score: Float = .89f) =
            ArabicWordMarks.stackedReading(a, reading(b, score), cut)
        assertEquals("مَلَّكَ", result("مَلَكَ", "مَلَّكَ"))
        assertEquals("عَلَّمَ", result("عَلَ", "عَلَّمَ", cut = true))
        assertNull(result("عَلَ", "عَلَّمَ"))
        assertNull(result("مَلَكَ", "مَلَّكَ", score = .4f))
        assertNull(result("مَلَكَ", "مَلَّبَ"))
        assertNull(result("مَلَكَ", "مَلَكَ"))
        assertNull(result("عَلَ", "عَلَّمَا", cut = true))
        assertNull(result("عَلَ", "عَلَّXَ", cut = true))
        assertNull(result("عَلَ", "عَلَّمّ", cut = true))
        val full = "مَلَّكَ"
        assertEquals(full, ArabicWordMarks.stackedReading("مَلَكَ", reading("مَلّكَ"), false, full))
        assertNull(ArabicWordMarks.stackedReading("مَلَكَ", reading("مَلّكَ", .7f), false, full))
        assertNull(ArabicWordMarks.stackedReading("مَلَكَ", reading("مّلَكَ"), false, full))
        assertNull(ArabicWordMarks.stackedReading("مَلَكَ", reading("مَلّكَ"), false))
    }

    @Test fun aSingleStrokeOrSuperscriptDoesNotLookLikeAStackedMark() {
        fun stack(vararg rows: String) = ArabicWordMarks.stackedMark(
            rows.joinToString("").map { if (it == '#') 0 else 0xffffff }.toIntArray(),
            rows[0].length, 0, 0, rows[0].length, rows.size)
        assertEquals(true, stack("..###", "###..", "#.#.#", "#####"))
        assertEquals(false, stack("#####", "#....", "####.", "#....", "#####"))
        assertEquals(false, stack(".....", ".....", "#.#.#", "#####"))
        assertEquals(false, stack("..###", "###..", ".....", "....."))
    }

    @Test fun usesThePeakOfTheSameCollapsedVowelWithoutChangingItsAlignment() {
        val word = "مَلَك"
        val original = reading(word)
        val vowelIndex = 1 // second fatha in visual (left-to-right) order
        val uncertain = original.ctcTokens.toMutableList()
        uncertain[vowelIndex] = uncertain[vowelIndex].copy(confidence = .51f, peakConfidence = .53f)
        assertNull(ArabicWordMarks.addition("مَلك", original.copy(ctcTokens = uncertain)))
        uncertain[vowelIndex] = uncertain[vowelIndex].copy(peakConfidence = .86f)
        assertEquals(word, ArabicWordMarks.addition("مَلك", original.copy(ctcTokens = uncertain)))
        assertNull(ArabicWordMarks.addition("مَلِك", original.copy(ctcTokens = uncertain)))
    }

    @Test fun anOrphanVowelCanRegainItsLetterButCannotChangeTheRestOfTheWord() {
        assertEquals("مَلَك", ArabicWordMarks.addition("َلك", reading("مَلَك")))
        assertEquals("مَلك", ArabicWordMarks.addition("َلك", reading("مَلك")))
        assertNull(ArabicWordMarks.addition("َلك", reading("مَلَك", .73f)))
        assertNull(ArabicWordMarks.addition("لَك", reading("مَلَك")))
        assertNull(ArabicWordMarks.addition("َلق", reading("مَلَك")))
    }

    @Test fun onlyAWeakFinalFathaCanMoveOneLetterAndOnlyWithStrongMatchingTokens() {
        val expected = reading("مَلَك")
        assertEquals("مَلَك", ArabicWordMarks.shiftedFatha("مَلكَ", .38f, expected))
        assertEquals("كَتَب", ArabicWordMarks.shiftedFatha("كَتبَ", .36f, reading("كَتَب")))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .92f, expected))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكِ", .32f, expected))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, reading("مَلِك")))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, reading("مَلَك", .71f)))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, reading("مَلَكَ")))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, reading("مَلَّك")))
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, reading("مَلَم")))
        val tokens = expected.ctcTokens.toMutableList()
        tokens[1] = tokens[1].copy(peakConfidence = .72f)
        assertNull(ArabicWordMarks.shiftedFatha("مَلكَ", .32f, expected.copy(ctcTokens = tokens)))
    }
}
