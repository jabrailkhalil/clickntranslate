package dev.clickn.translate.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ArabicWordMarksTest {
    private fun reading(word: String, score: Float = .93f) = PaddleRecognitionCandidate(
        word, score, PaddleCropOrientation.ORIGINAL, ctcTokens = word.reversed().mapIndexed { i, c ->
            PaddleCtcToken(c.toString(), i, score)
        })

    @Test fun leadingEdgeMayOnlyRestoreOneConfidentArabicLetter() {
        assertEquals("يقرأ", ArabicWordMarks.leadingAddition("قرأ", reading("يقرأ")))
        assertEquals("اشتريت", ArabicWordMarks.leadingAddition("شتريت", reading("اشتريت")))
        for (text in listOf("قرأ", "يقرر", "يقرأُ", "قرأه", "سيقرأ", "ي قرأ", "Aقرأ", "َقرأ", "١قرأ")) {
            assertNull(text, ArabicWordMarks.leadingAddition("قرأ", reading(text)))
        }
        val strong = reading("يقرأ")
        val tokens = strong.ctcTokens.toMutableList()
        tokens[tokens.lastIndex] = tokens.last().copy(confidence = .3f, peakConfidence = .35f)
        assertNull(ArabicWordMarks.leadingAddition("قرأ", strong.copy(ctcTokens = tokens)))
        assertNull(ArabicWordMarks.leadingAddition("قرأ", strong.copy(ctcTokens = emptyList())))
        assertNull(ArabicWordMarks.leadingAddition("قرأ", strong.copy(score = Float.NaN)))
        assertNull(ArabicWordMarks.leadingAddition("قرأ", strong.copy(ctcTokens = reading("نقرأ").ctcTokens)))
    }

    @Test fun acceptsOnlyAnAdditionalVowelOnAPreviouslyUnmarkedLetter() {
        assertEquals("مَلَك", ArabicWordMarks.addition("مَلك", reading("مَلَك")))
        assertEquals("كُتِبَ", ArabicWordMarks.addition("كتِبَ", reading("كُتِبَ")))
        assertNull(ArabicWordMarks.addition("عِلم", reading("عَلَم")))
        assertNull(ArabicWordMarks.addition("مَلك", reading("مَلَك", .35f)))
        assertNull(ArabicWordMarks.addition("قلمًا", reading("قلمًَا")))
        assertNull(ArabicWordMarks.addition("مَلك", reading("مَلَكٌ")))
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

    @Test fun onlyAWeakFinalFathaWithAnEarlierVowelAndAnEmptySlotCanMove() {
        assertEquals(true, ArabicWordMarks.mayHaveDisplacedFatha("مَلكَ", .38f))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("مَلكَ", .5f))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("مَلكَ", Float.NaN))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("مَلّكَ", .35f))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("مَلِكَ", .35f))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("مَلكِ", .35f))
        assertEquals(false, ArabicWordMarks.mayHaveDisplacedFatha("الملكَ", .35f))
    }

    @Test fun realignmentCannotChangeLettersVowelKindOrAnyEarlierMark() {
        val source = "مَلكَ"
        assertEquals("مَلَك", ArabicWordMarks.realignedFatha(source, reading("مَلَك")))
        assertEquals("عَلَم", ArabicWordMarks.realignedFatha("عَلمَ", reading("عَلَم")))
        for (text in listOf("مَلِك", "مُلكَ", "مَلك", "مَلَكَ", "مَلَق", "ملك", "")) {
            assertNull(text, ArabicWordMarks.realignedFatha(source, reading(text)))
        }
        val predicted = reading("مَلَك")
        val weak = predicted.ctcTokens.toMutableList()
        weak[1] = weak[1].copy(peakConfidence = .55f)
        assertNull(ArabicWordMarks.realignedFatha(source, predicted.copy(ctcTokens = weak)))
        assertNull(ArabicWordMarks.realignedFatha(source, predicted.copy(score = .65f)))
        assertNull(ArabicWordMarks.realignedFatha(source, predicted.copy(ctcTokens = emptyList())))
    }
}
