package dev.clickn.translate.gallery

import java.nio.file.Files
import java.nio.file.Path
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class GalleryExplicitInputRemovalTest {
    @Test fun deletingTaskRetainsForeignReferencesAndOtherTaskFolders() {
        val files = Files.createTempDirectory("gallery-input-removal")
        try {
            val selected = UUID.randomUUID().toString()
            val other = UUID.randomUUID().toString()
            fun input(id: String): Path = Files.createDirectories(files.resolve("gallery_translation").resolve(id))
                .resolve("image").also { Files.write(it, byteArrayOf(7)) }
            val selectedFile = input(selected)
            val otherFile = input(other)
            val shared = GalleryPrivateInputReference(other, selectedFile.toString())
            removeGalleryInputsForTask(files, selected, listOf(shared))
            assertTrue(Files.isRegularFile(selectedFile))
            removeGalleryInputsForTask(files, "../" + other, emptyList())
            assertTrue(Files.isRegularFile(otherFile))
            removeGalleryInputsForTask(files, selected, emptyList())
            assertFalse(Files.exists(selectedFile))
            assertTrue(Files.isRegularFile(otherFile))
        } finally {
            files.toFile().deleteRecursively()
        }
    }
}
