package dev.clickn.translate.dictionary

/** SQLite v1 interchange schema, shared with the project's dictionary pack writer. */
object DictionaryPackContract {
    const val SCHEMA_VERSION = 1
    const val METADATA_TABLE = "dictionary_metadata"
    const val ENTRIES_TABLE = "dictionary_entries"
    const val FORMS_TABLE = "dictionary_forms"
    const val SENSES_TABLE = "dictionary_senses"

    val requiredColumns: Map<String, Set<String>> = buildMap {
        put(METADATA_TABLE, setOf("key", "value"))
        put(ENTRIES_TABLE, setOf("id", "headword", "normalized_headword", "lemma", "reading", "phonetic", "inflections"))
        put(FORMS_TABLE, setOf("entry_id", "normalized_form"))
        put(SENSES_TABLE, setOf("entry_id", "position", "part_of_speech", "definition", "form_note"))
    }
}
