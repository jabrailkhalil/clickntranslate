package dev.clickn.translate.overlay

import dev.clickn.translate.translate.WordResult

internal data class DictionaryTextLabels(
    val phonetic: String,
    val partOfSpeech: String,
    val definitions: String,
    val inflections: String,
    val synonyms: String,
    val difficultyNotes: String,
    val examples: String,
)

internal enum class DictionaryTextRole { LABEL, BODY, MUTED, MONOSPACE }

internal data class DictionaryTextSegment(val text: String, val role: DictionaryTextRole)

internal fun dictionaryTextSegments(wordResult: WordResult, labels: DictionaryTextLabels) =
    buildList {
        wordResult.writeDictionary(labels) { text, role -> add(DictionaryTextSegment(text, role)) }
    }

internal fun dictionaryPlainText(wordResult: WordResult, labels: DictionaryTextLabels): String =
    buildString {
        wordResult.writeDictionary(labels) { text, _ -> append(text) }
    }

private fun WordResult.writeDictionary(labels: DictionaryTextLabels, emit: (String, DictionaryTextRole) -> Unit) {
    val body = DictionaryTextRole.BODY
    val label = DictionaryTextRole.LABEL
    var atStart = true
    fun startSection() {
        if (!atStart) emit("\n\n", body)
        atStart = false
    }
    fun bullets(title: String, values: List<String>) {
        if (values.isEmpty()) return
        startSection()
        emit(title, label)
        emit(values.joinToString(separator = "\n・", prefix = "\n・"), body)
    }

    val sensesToShow = effectiveSenses()
    val showParts = sensesToShow.isEmpty() && pos.isNotEmpty()
    if (phonetic.isNotBlank() || showParts) {
        startSection()
        if (phonetic.isNotBlank()) {
            emit("${labels.phonetic}  ", label)
            emit(phonetic, DictionaryTextRole.MONOSPACE)
            if (showParts) emit("\n", body)
        }
        if (showParts) {
            emit("${labels.partOfSpeech}  ", label)
            emit(pos.joinToString(" / "), body)
        }
    }

    if (sensesToShow.isNotEmpty()) {
        startSection()
        sensesToShow.forEachIndexed { index, sense ->
            var prefix = if (index == 0) "" else "\n\n"
            if (sense.partOfSpeech.isNotBlank()) {
                if (prefix.isNotEmpty()) emit(prefix, body)
                emit(sense.partOfSpeech, label)
                prefix = ""
            }
            emit(numberedMeanings(sense.definitions, prefix), body)
            if (sense.formNote.isNotBlank()) emit("\n${labels.inflections}  ${sense.formNote}", DictionaryTextRole.MUTED)
        }
    } else if (definitions.isNotEmpty()) {
        startSection()
        emit(labels.definitions, label)
        emit(numberedMeanings(definitions), body)
    }

    bullets(labels.inflections, inflections)
    if (synonyms.isNotEmpty()) {
        startSection()
        emit(labels.synonyms, label)
        emit(synonyms.joinToString(separator = " / ", prefix = "\n"), body)
    }
    bullets(labels.difficultyNotes, difficultyNotes)
    if (examples.isNotEmpty()) {
        startSection()
        emit(labels.examples, label)
        for (example in examples) {
            emit("\n・${example.src}", DictionaryTextRole.MUTED)
            emit("\n  ${example.dst}", body)
        }
    }
}

private fun numberedMeanings(values: List<String>, prefix: String = ""): String = buildString {
    append(prefix)
    values.forEachIndexed { index, value ->
        append('\n').append(index + 1).append(". ").append(value)
    }
}
