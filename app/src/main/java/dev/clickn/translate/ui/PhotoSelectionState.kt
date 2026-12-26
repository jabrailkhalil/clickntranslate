package dev.clickn.translate.ui

import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy

/** A consumed share stays consumed after rotation, including when its selection was cleared. */
internal data class PhotoSelectionState(
    val handledShareId: Long = 0,
    val uris: List<String> = emptyList(),
) {
    fun acceptShare(id: Long, incoming: List<String>): PhotoSelectionState =
        if (id <= 0 || id == handledShareId || incoming.isEmpty()) this
        else PhotoSelectionState(id, GalleryTranslationWorkPolicy.normalizeSelection(incoming))

    fun select(next: List<String>): PhotoSelectionState =
        copy(uris = GalleryTranslationWorkPolicy.normalizeSelection(next))

    fun save(): List<String> = listOf(handledShareId.toString()) + uris

    companion object {
        fun restore(saved: List<String>): PhotoSelectionState = PhotoSelectionState(
            handledShareId = saved.firstOrNull()?.toLongOrNull()?.coerceAtLeast(0) ?: 0,
            uris = GalleryTranslationWorkPolicy.normalizeSelection(saved.drop(1)),
        )
    }
}

/**
 * A picker can return the same URI after access is restored or the file changes.
 * Its identity in the selection stays stable, while that photo's reads must start afresh.
 */
internal data class GalleryPickerRefresh(
    private val lastRevision: Long = 0,
    private val revisions: Map<String, Long> = emptyMap(),
) {
    fun revisionOf(uri: String): Long = revisions[uri] ?: 0L

    fun afterPicker(selectedUris: List<String>, returnedUris: List<String>): GalleryPickerRefresh {
        if (returnedUris.isEmpty()) return this
        val picked = GalleryTranslationWorkPolicy.normalizeSelection(returnedUris).toHashSet()
        val revision = lastRevision + 1
        val next = buildMap {
            for (uri in GalleryTranslationWorkPolicy.normalizeSelection(selectedUris)) {
                if (uri in picked) put(uri, revision)
                else revisions[uri]?.let { put(uri, it) }
            }
        }
        return if (next == revisions) this else GalleryPickerRefresh(revision, next)
    }
}
