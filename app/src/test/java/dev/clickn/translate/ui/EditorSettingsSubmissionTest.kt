package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationPresetCatalog
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Test

class EditorSettingsSubmissionTest {
    @Test fun normalizationPreservesDraftTextAndUnrelatedFields() {
        val draft = Settings(model = " local ", ttsMiniMaxBaseUrl = "http://10.0.0.8:5000",
            apiTimeoutSeconds = 800, floatingButtonSizeDp = 9, ttsMimoVoice = "  ",
            dictionaryPrompt = "  {source}  ", pinnedLanguages = listOf("ar"), ttsSpeed = 8f)
        val clean = normalizeEditorDraft(draft)
        assertEquals("local", clean.model)
        assertEquals(300, clean.apiTimeoutSeconds)
        assertEquals(32, clean.floatingButtonSizeDp)
        assertEquals(4f, clean.ttsSpeed)
        assertEquals("mimo_default", clean.ttsMimoVoice)
        assertEquals("  {source}  ", clean.dictionaryPrompt)
        assertEquals(listOf("ar"), clean.pinnedLanguages)
        assertEquals(listOf("10.0.0.8"), clean.cleartextAllowedHosts)
        assertEquals(clean, normalizeEditorDraft(clean))
    }

    @Test fun activeSelectionUsesMatchingContentsAndLocalCredentials() = runBlocking {
        val base = Settings(model = "chosen-model")
        val first = TranslationPresetCatalog.fromSettings("p1", "First", "1", base)
        val second = first.copy(id = "p2", name = "Second")
        val form = base.copy(translationPresets = listOf(first, second), activeTranslationPresetId = second.id)
        assertEquals("p2", editorPresetId(form) { setOf("p1", "p2") })
        assertEquals("p1", editorPresetId(form) { setOf("p1") })
        assertEquals("", editorPresetId(form) { emptySet() })
        assertEquals("", editorPresetId(form.copy(model = "another model")) { error("No matching profile needs credentials") })
    }
}
