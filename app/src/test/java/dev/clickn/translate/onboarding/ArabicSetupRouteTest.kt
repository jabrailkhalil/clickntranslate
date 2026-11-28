package dev.clickn.translate.onboarding

import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.OcrLanguageCapability
import org.junit.Assert.*
import org.junit.Test

class ArabicSetupRouteTest {
    @Test fun downloadedArabicReaderMatchesTheEngineSavedByTheWizard() {
        for (usage in OnboardingUsage.entries) for (method in OnboardingTranslationMethod.entries) {
            for (tag in listOf("ar", "ar-EG", "AR_SA")) {
                val draft = OnboardingDraft(sourceLang = tag, targetLang = "en", usage = usage, translationMethod = method)
                val model = OnboardingPolicy.recommendedPaddleModelVersion(draft)
                assertEquals(PaddleModelVersion.V5_ARABIC, model)
                assertTrue(OnboardingStep.RECOMMENDED_MODELS_DOWNLOAD in OnboardingPolicy.stepsFor(draft))
                val saved = OnboardingPolicy.apply(Settings(), draft)
                assertEquals(OcrEngineKind.PADDLE_ONNX, saved.ocrEngine)
                assertEquals(model, saved.paddleModelVersion)
                assertTrue(OcrLanguageCapability.supports(saved.ocrEngine, "ar", paddleModelVersion = saved.paddleModelVersion))
            }
        }
    }

    @Test fun setupDiagnosticsNeverIncludeTheUserKeyOrPrivateEndpoint() {
        val draft = OnboardingDraft(cloudApiKey = "a-private-key", cloudBaseUrl = "https://private.example.net")
        assertFalse(draft.toString().contains("private"))
    }
}
