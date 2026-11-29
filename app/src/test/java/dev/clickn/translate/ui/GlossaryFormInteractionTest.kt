package dev.clickn.translate.ui

import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.glossary.GlossaryImportConflictPolicy
import dev.clickn.translate.glossary.GlossaryImportJson
import dev.clickn.translate.glossary.GlossaryImportPreviewPolicy
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GlossaryFormInteractionTest {
    @Test fun editingTheScopedTermChangesStoredFlagsAndKeepsTheCaseSensitiveKey() {
        val form = GlossaryFormState("en", "ru", null)
        form.scopeMode = GlossaryScopeMode.SELECTED_APP
        form.selectedApp = SelectableApp("fixture.reader", "Reader")
        form.category = GlossaryTermCategory.PERSON
        form.caseSensitive = true
        form.enabled = false
        val entry = form.newTerm(" Alice ", " Алиса ")
        assertEquals("fixture.reader", entry.scopePackage)
        assertEquals(GlossaryTermCategory.PERSON, entry.category)
        assertTrue(entry.caseSensitive)
        assertFalse(entry.enabled)
        assertEquals("Alice", entry.normalizedSourceTerm)
        assertEquals("Алиса", entry.targetTerm)
    }

    @Test fun changingSkipToReplaceMakesTwoRowsImportableWhileRetainingAllSelections() {
        val form = GlossaryFormState("en", "ru", null)
        val existing = form.newTerm("Existing", "old")
        val document = GlossaryImportJson.parse("""[{"source":"Existing","target":"new"},{"source":"Station","target":"Станция"},{"source":"Invalid","target":""}]""")
        val selection = GlossaryImportPreviewPolicy.defaultSelection(document)
        fun chosenTerms(): List<GlossaryTermEntity> {
            val options = form.forImport()
            val preview = GlossaryImportPreviewPolicy.preview(document, listOf(existing), options, selection)
            assertTrue(preview.canImport)
            return GlossaryImportPreviewPolicy.buildTerms(preview, options)
        }
        assertEquals(listOf("Station"), chosenTerms().map { it.sourceTerm })
        form.conflicts = GlossaryImportConflictPolicy.OVERWRITE
        assertEquals(mapOf("Existing" to "new", "Station" to "Станция"), chosenTerms().associate { it.sourceTerm to it.targetTerm })
    }
}
