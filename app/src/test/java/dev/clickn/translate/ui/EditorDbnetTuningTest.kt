package dev.clickn.translate.ui

import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Test

class EditorDbnetTuningTest {
    @Test fun invalidSampleLeavesLastCompleteDetectorConfigurationIntact() {
        val saved = Settings(dbnetProbThresh = .3f, dbnetBoxScoreThresh = .6f, mangaOcrDbnetUnclipRatio = 1.8f)
        for (values in listOf(listOf(Float.NaN, .5f, 1.5f), listOf(.4f, Float.NaN, 2f), listOf(.1f, .2f, Float.NaN))) {
            assertEquals(saved, saved.withDetectorTuning(OcrEngineKind.MANGA_OCR_JA, values[0], values[1], values[2]))
        }
    }

    @Test fun everyEngineKeepsTheOtherDetectorExpansionAndAllUnrelatedFields() {
        val old = Settings(dbnetUnclipRatio = 1.3f, mangaOcrDbnetUnclipRatio = 2.2f, model = "selected")
        for (engine in OcrEngineKind.entries) {
            val expected = if (engine == OcrEngineKind.MANGA_OCR_JA)
                old.copy(dbnetProbThresh = .05f, dbnetBoxScoreThresh = .8f, mangaOcrDbnetUnclipRatio = 2.6f)
            else old.copy(dbnetProbThresh = .05f, dbnetBoxScoreThresh = .8f, dbnetUnclipRatio = 2.6f)
            assertEquals(engine.name, expected, old.withDetectorTuning(engine, -1f, Float.POSITIVE_INFINITY, 99f))
        }
    }

    @Test fun switchingDetectorsKeepsBothSavedRatios() {
        val old = Settings(dbnetUnclipRatio = 1.25f, mangaOcrDbnetUnclipRatio = 2f)
        val edited = old.withDetectorTuning(OcrEngineKind.MANGA_OCR_JA, .3f, .5f, 1.45f)
            .withDetectorTuning(OcrEngineKind.ML_KIT_AUTO, 3f, -1f, Float.NEGATIVE_INFINITY)
        assertEquals(old.copy(dbnetProbThresh = .5f, dbnetBoxScoreThresh = .2f,
            dbnetUnclipRatio = 1.2f, mangaOcrDbnetUnclipRatio = 1.45f), edited)
    }
}
