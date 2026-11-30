package dev.clickn.translate.ui

import dev.clickn.translate.R
import dev.clickn.translate.data.TranslationPresetCatalog
import org.junit.Assert.*
import org.junit.Test

class PresetRowActionsTest {
    private val custom = "custom_manga"
    private val builtIn = TranslationPresetCatalog.BUILTIN_MANGA_JA_ZH
    private val missing = TranslationPresetModelIssue(TranslationPresetModelIssueKind.PADDLE_MISSING)
    private val unsupported = TranslationPresetModelIssue(TranslationPresetModelIssueKind.LOCAL_LLM_UNSUPPORTED)

    @Test fun activeBuiltInAndReadyCustomOfferDifferentActionsDuringTheSameDownload() {
        val selected = PresetRowActions(builtIn, builtIn, emptyList(), custom, true)
        assertTrue(selected.selected)
        assertEquals(R.string.settings_translation_preset_applied_button, selected.applyLabel)
        assertFalse(selected.canApply)
        assertFalse(selected.canDelete)
        assertNull(selected.downloadLabel)
        assertFalse(selected.showBusyHint)

        val ready = PresetRowActions(custom, builtIn, emptyList(), null, true)
        assertFalse(ready.selected)
        assertEquals(R.string.settings_translation_preset_apply, ready.applyLabel)
        assertTrue(ready.canApply)
        assertTrue(ready.canDelete)
        assertNull(ready.downloadLabel)
    }

    @Test fun mixedRequirementsExposeDownloadAndKeepApplyBlockedWhileOwnerControlsTheLabel() {
        val issues = listOf(unsupported, missing)
        val idle = PresetRowActions(custom, builtIn, issues, null, false)
        assertEquals(R.string.settings_translation_preset_download_models, idle.downloadLabel)
        assertTrue(idle.canDownload)
        assertFalse(idle.canApply)

        val running = PresetRowActions(custom, builtIn, issues, custom, true)
        assertEquals(R.string.settings_translation_preset_downloading_models, running.downloadLabel)
        assertFalse(running.canDownload)
        assertFalse(running.showBusyHint)

        val blocked = PresetRowActions(custom, builtIn, issues, builtIn, true)
        assertEquals(R.string.settings_translation_preset_download_models, blocked.downloadLabel)
        assertFalse(blocked.canDownload)
        assertTrue(blocked.showBusyHint)
    }

    @Test fun unsupportedOnlyPresetHasNeitherDownloadActionNorBusyHint() {
        val actions = PresetRowActions(custom, builtIn, listOf(unsupported), null, true)
        assertFalse(actions.canApply)
        assertNull(actions.downloadLabel)
        assertFalse(actions.canDownload)
        assertFalse(actions.showBusyHint)
    }
}
