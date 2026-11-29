package dev.clickn.translate.ui

import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class GlossaryEditorDraftTest {
    @Test fun aFailedLibraryWriteKeepsTheDraftAvailableForRetry() = runBlocking {
        val write = LibraryEntryWrite()
        val waiting = CompletableDeferred<Boolean>()
        val pending = launch(start = CoroutineStart.UNDISPATCHED) { write.submit { waiting.await() } }
        assertTrue(write.running)
        assertFalse(write.submit { error("duplicate submission") })
        pending.cancelAndJoin()
        assertFalse(write.running)
        assertFalse(write.failed)
        assertFalse(write.submit { false })
        assertTrue(write.failed)
        assertFalse(write.submit { throw java.io.IOException("store busy") })
        assertTrue(write.failed)
        assertTrue(write.submit { true })
        assertFalse(write.failed)
    }

    @Test fun editedTermRetainsDatabaseIdentityAndUsesTheNewCaseRule() {
        val saved = GlossaryTermEntity(id = 42L, sourceLang = "en", targetLang = "es", sourceTerm = "two", targetTerm = "dos",
            category = GlossaryTermCategory.PERSON, scopePackage = "before", createdAtMs = 12, updatedAtMs = 20)
        val edit = GlossaryEditorDraft.open(saved, "fr", "de").copy(source = "  Ana  ", target = "Ana", caseSensitive = true, enabled = false)
        assertTrue(edit.hasTerms(false))
        val term = edit.entry(saved, false, SelectableApp("sample.es", "Lector"))
        assertEquals(42L, term.id)
        assertEquals(12L, term.createdAtMs)
        assertEquals(20L, term.updatedAtMs)
        assertEquals("Ana", term.normalizedSourceTerm)
        assertTrue(term.caseSensitive)
        assertFalse(term.enabled)
        assertEquals("en", term.sourceLang)
        assertEquals("es", term.targetLang)
        assertEquals("sample.es", term.scopePackage)
        assertEquals("Lector", term.appLabel)
        assertEquals(GlossaryTermCategory.PERSON, term.category)
    }

    @Test fun preservationUsesOnlyTheSourceAndCannotAccidentallyKeepATranslationOrAppScope() {
        val draft = GlossaryEditorDraft.open(null, "ar", "en")
        assertFalse(draft.hasTerms(true))
        val edit = draft.copy(source = "مَلَك")
        assertFalse(edit.hasTerms(false))
        assertTrue(edit.hasTerms(true))
        val term = edit.entry(null, true, null)
        assertEquals("مَلَك", term.sourceTerm)
        assertEquals(term.sourceTerm, term.targetTerm)
        assertEquals("ar", term.sourceLang)
        assertEquals("*", term.targetLang)
        assertEquals(GlossaryTermCategory.PRESERVE_SOURCE, term.category)
        assertEquals("", term.scopePackage)
        assertTrue(term.enabled)
    }
}
