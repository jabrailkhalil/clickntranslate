package dev.clickn.translate.translate

import dev.clickn.translate.data.OpenAiRequestOptions
import dev.clickn.translate.data.RuntimeTranslationVisualContext
import dev.clickn.translate.data.Settings
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class RemoteImagePermissionTest {
    @Test fun changingTheSwitchBeforeStreamingDropsTheImageAndReusesOnlyTextResults() = runBlocking {
        for (family in RemoteLlmFamily.entries) {
            val requests = mutableListOf<Pair<Boolean, Boolean>>()
            val session = RemoteLlmSession(family, Json, TranslationCache(), { it }, {}) {
                settings, prompt, streaming, _, emit ->
                val hasImage = settings.runtimeTranslationVisualContext != null
                assertEquals(hasImage, prompt.visualContextFingerprint.isNotEmpty())
                requests.add(streaming to hasImage)
                val result = if (hasImage) "with image" else "plain"
                emit?.invoke(result)
                result
            }
            val image = RuntimeTranslationVisualContext("image/jpeg", "aQ==", 1, 1, 1, "test", emptyList(), false)
            val enabled = Settings(translatorEngine = family.engine, sourceLang = "en", targetLang = "fr",
                openAiRequestOptions = OpenAiRequestOptions(sendScreenImage = true),
                runtimeTranslationVisualContext = image)
            val disabled = enabled.copy(openAiRequestOptions = enabled.openAiRequestOptions.copy(sendScreenImage = false))
            assertTrue(session.shared(enabled))
            assertFalse(session.shared(disabled))
            assertEquals("with image", session.translate("sentence", enabled))
            assertEquals(listOf("plain"), session.stream("sentence", disabled).toList())
            assertEquals("plain", session.translate("sentence", disabled.copy(runtimeTranslationVisualContext = null)))
            assertEquals("with image", session.translate("sentence", enabled))
            assertEquals(listOf(false to true, true to false), requests)
            assertSame(image, disabled.runtimeTranslationVisualContext)
        }
    }
}
