package dev.clickn.translate.ui

import dev.clickn.translate.data.BaiduOcrEndpoint
import dev.clickn.translate.data.BaiduOcrLanguage
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class EditorOcrLanguageReviewTest {
    private val latin = Settings(sourceLang = "en", ocrEngine = OcrEngineKind.ML_KIT_LATIN)

    @Test
    fun firstObservationIsSilentThenEngineChangeOffersItsLanguage() {
        val review = EditorOcrLanguageReview()
        assertNull(review.update(latin))
        val issue = review.update(latin.copy(ocrEngine = OcrEngineKind.ML_KIT_JAPANESE)) as OcrLangIssue.FixSource
        assertEquals("en", issue.sourceCode)
        assertEquals("ja", issue.recommendedSourceCode)
    }

    @Test
    fun sourceChangeWinsWhenBothInputsChangeAndDismissalExpiresWhenLeavingLanguage() {
        val review = EditorOcrLanguageReview()
        review.update(latin)
        val korean = latin.copy(sourceLang = "ko", ocrEngine = OcrEngineKind.ML_KIT_JAPANESE)
        val issue = review.update(korean) as OcrLangIssue.FixOcr
        assertEquals(OcrEngineKind.ML_KIT_KOREAN, issue.recommendation.engine)
        review.keep(issue.sourceCode)
        assertNull(review.update(korean.copy(ocrEngine = OcrEngineKind.ML_KIT_CHINESE)))
        assertNull(review.update(korean.copy(sourceLang = "")))
        assertNotNull(review.update(korean))
    }

    @Test
    fun supportedCloudLanguageIsTunedOnlyAfterEdits() {
        val review = EditorOcrLanguageReview()
        val cloud = latin.copy(ocrEngine = OcrEngineKind.BAIDU, baiduOcrEndpoint = BaiduOcrEndpoint.ACCURATE_BASIC,
            baiduOcrLanguage = BaiduOcrLanguage.AUTO_DETECT)
        review.update(cloud)
        val next = cloud.copy(sourceLang = "ja")
        val issue = review.update(next) as OcrLangIssue.FixOcr
        assertEquals("ja", issue.recommendation.baiduLanguage?.bcp47)
        assertNull(review.update(next))
    }
}
