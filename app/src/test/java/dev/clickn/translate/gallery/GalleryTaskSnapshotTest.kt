package dev.clickn.translate.gallery

import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.data.TranslatorEngine
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class GalleryTaskSnapshotTest {
    private val json = Json { ignoreUnknownKeys = true }

    @Test fun galleryRoutesSurviveRetriesWithoutSerializingCredentialsOrChangingSharedPresets() {
        val settings = Settings(sourceLang = "ja", targetLang = "zh-CN", translatorEngine = TranslatorEngine.LOCAL_SAKURA,
            ocrEngine = OcrEngineKind.ML_KIT_AUTO, youdaoAppKey = "private-id", youdaoAppSecret = "private-secret",
            autoOcr = AutoOcrSettings(mapOf("ja" to AutoOcrRoute(OcrEngineKind.YOUDAO))))
        val preset = TranslationPresetCatalog.fromSettings("gallery_owned", "owned", "owned", settings)
        val automatic = GalleryTranslationWorkPolicy.automaticRoutes(settings)
        val encoded = encodeGalleryTaskSnapshot(preset, automatic, json)
        assertFalse(encoded.contains("private-id"))
        assertFalse(encoded.contains("private-secret"))
        assertFalse(json.encodeToString(preset).contains("galleryAutoOcr"))
        val restored = decodeGalleryTaskConfiguration(task(settings).copy(settingsSnapshotJson = encoded), json)
        assertEquals(preset, restored.preset)
        assertEquals(automatic, restored.automatic)
        assertTrue(GalleryTranslationWorkPolicy.requiresNetwork(preset.ocrEngine, preset.translatorEngine, restored.automatic))
        assertEquals(AutoOcrSettings(), decodeGalleryTaskConfiguration(task(settings), json).automatic)
    }

    @Test fun originalSchemaOneSnapshotStillDecodesWhenDefaultFieldsWereOmitted() {
        val settings = Settings()
        val task = task(settings)
        val snapshot = decodeGalleryTaskSnapshot(task, json)
        assertEquals(settings.ocrEngine, snapshot.ocrEngine)
        assertEquals(settings.translatorEngine, snapshot.translatorEngine)
        assertEquals("gallery_owned", snapshot.id)
    }

    @Test fun persistedRegionalRouteIsKeptRatherThanReplacedByCurrentDefaults() {
        val original = Settings(sourceLang = "ar", targetLang = "en-GB", translatorEngine = TranslatorEngine.GOOGLE)
        val snapshot = decodeGalleryTaskSnapshot(task(original), json)
        assertEquals("ar", snapshot.sourceLang)
        assertEquals("en-GB", snapshot.targetLang)
        assertEquals(TranslatorEngine.GOOGLE, snapshot.translatorEngine)
    }

    @Test fun blankSnapshotHasNoInventedLegacyProviderFallback() {
        val task = task(Settings()).copy(settingsSnapshotJson = "   ")
        assertProblem(task, GallerySnapshotProblem.MISSING)
    }

    @Test fun malformedSnapshotFailsWithoutExposingStoredPromptOrEndpoint() {
        val fragment = "private-stored-prompt"
        val failure = assertProblem(task(Settings()).copy(settingsSnapshotJson = "{\"$fragment\":"), GallerySnapshotProblem.INVALID)
        assertFalse(failure.message.orEmpty().contains(fragment))
        assertNull(failure.cause)
    }

    @Test fun anotherTaskCredentialOwnerOrContradictoryRouteIsRejected() {
        val original = task(Settings(sourceLang = "ar", targetLang = "en", translatorEngine = TranslatorEngine.GOOGLE))
        assertProblem(original.copy(id = "successor"), GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
        assertProblem(original.copy(translatorEngine = TranslatorEngine.OPENAI.name), GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
        assertProblem(original.copy(ocrEngine = OcrEngineKind.BAIDU.name), GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
        assertProblem(original.copy(sourceLang = "ja"), GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
        assertProblem(original.copy(targetLang = "zh-CN"), GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
    }

    private fun task(settings: Settings): GalleryTranslationTaskEntity {
        val snapshot = TranslationPresetCatalog.fromSettings("gallery_owned", "owned", "owned", settings)
        return GalleryTranslationTaskEntity(
            id = "owned", createdAtMs = 1, sourceLang = settings.sourceLang, targetLang = settings.targetLang,
            ocrEngine = settings.ocrEngine.name, translatorEngine = settings.translatorEngine.name,
            presetName = "owned", settingsSnapshotJson = json.encodeToString(snapshot), totalCount = 1,
        )
    }

    private fun assertProblem(task: GalleryTranslationTaskEntity, expected: GallerySnapshotProblem): GalleryTaskSnapshotException {
        val failure = runCatching { decodeGalleryTaskSnapshot(task, json) }.exceptionOrNull()
        assertTrue(failure is GalleryTaskSnapshotException)
        failure as GalleryTaskSnapshotException
        assertEquals(expected, failure.problem)
        return failure
    }
}
