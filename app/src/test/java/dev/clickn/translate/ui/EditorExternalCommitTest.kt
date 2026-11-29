package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationPresetCatalog
import org.junit.Assert.*
import org.junit.Test

class EditorExternalCommitTest {
    @Test fun importWinsConflictsAndPreservesUntouchedDraftFieldsAndTypingDuringImport() {
        val saved = Settings(promptTemplate = "previous", apiTimeoutSeconds = 15)
        val editing = saved.copy(promptTemplate = "old draft", apiTimeoutSeconds = 50, ttsEmotion = "unsaved")
        val committed = saved.copy(promptTemplate = "bundle", apiTimeoutSeconds = 25)
        val visible = editing.copy(apiTimeoutSeconds = 75)
        val result = editorAfterCommit(SettingsEditingSnapshot(saved, editing), visible, committed, null)
        assertEquals(committed, result.persisted)
        assertEquals("bundle", result.draft.promptTemplate)
        assertEquals(75, result.draft.apiTimeoutSeconds)
        assertEquals("unsaved", result.draft.ttsEmotion)
    }

    @Test fun choosingProfileRestoresItsFieldsEvenWhenDiskValueAlreadyMatches() {
        val saved = Settings(baseUrl = "https://example.invalid/v1", apiKey = "saved", model = "model-a")
        val profile = TranslationPresetCatalog.fromSettings("a", "Profile A", "A", saved)
        val initial = saved.copy(translationPresets = listOf(profile))
        val editing = initial.copy(model = "model-b", apiKey = "pending", ttsEmotion = "keep")
        val committed = initial.copy(activeTranslationPresetId = profile.id)
        val result = editorAfterCommit(SettingsEditingSnapshot(initial, editing), editing, committed, profile.id)
        assertEquals("model-a", result.draft.model)
        assertEquals("saved", result.draft.apiKey)
        assertEquals("keep", result.draft.ttsEmotion)
        assertEquals(profile.id, result.draft.activeTranslationPresetId)
    }
}
