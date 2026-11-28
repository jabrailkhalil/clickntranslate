package dev.clickn.translate.dictionary

import org.junit.Assert.*
import org.junit.Test

class DictionarySchemaInterchangeTest {
    @Test fun previousSqliteWritersRemainReadable() {
        // These are the column definitions emitted by the independent SQLite v1 exporter.
        val columns = mapOf(
            "dictionary_entries" to "id headword normalized_headword lemma reading phonetic inflections",
            "dictionary_senses" to "entry_id position part_of_speech definition form_note",
            "dictionary_forms" to "entry_id normalized_form",
            "dictionary_metadata" to "key value",
        )
        assertEquals(1, DictionaryPackContract.SCHEMA_VERSION)
        assertEquals(columns.mapValues { it.value.split(' ').toSet() }, DictionaryPackContract.requiredColumns)
    }
}
