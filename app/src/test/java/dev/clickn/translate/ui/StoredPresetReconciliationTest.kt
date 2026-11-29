package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import org.junit.Assert.*
import org.junit.Test

class StoredPresetReconciliationTest {
    @Test fun aLateMatchCannotResetAnExplicitSelectionOrAFreshEdit() {
        val saved = Settings(activeTranslationPresetId = "first")
        val chosen = saved.copy(activeTranslationPresetId = "second")
        val changed = saved.copy(targetLang = "uk")
        assertSame(chosen, reconcilePresetSelection(saved, chosen, ""))
        assertSame(changed, reconcilePresetSelection(saved, changed, "third"))
        assertSame(saved, reconcilePresetSelection(saved, saved, "first"))
        assertEquals("", reconcilePresetSelection(saved, saved, "").activeTranslationPresetId)
    }
}
