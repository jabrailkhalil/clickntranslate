// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.gallery

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

class GalleryTranslatedPreviewPolicyTest {

    @Test
    fun galleryResultUsesTranslatedPreview_isTableDriven() {
        data class Case(
            val name: String,
            val status: GalleryItemStatus,
            val renderMode: GalleryExportRenderMode,
            val expected: Boolean,
        )

        listOf(
            Case(
                "successful fixed block result",
                GalleryItemStatus.SUCCEEDED,
                GalleryExportRenderMode.FIXED_BLOCKS,
                true,
            ),
            Case(
                "successful adaptive block result",
                GalleryItemStatus.SUCCEEDED,
                GalleryExportRenderMode.ADAPTIVE_BLOCKS,
                true,
            ),
            Case(
                "successful floating window result stays original",
                GalleryItemStatus.SUCCEEDED,
                GalleryExportRenderMode.UNSUPPORTED_FLOATING,
                false,
            ),
            Case(
                "queued result stays original",
                GalleryItemStatus.QUEUED,
                GalleryExportRenderMode.FIXED_BLOCKS,
                false,
            ),
            Case(
                "running result stays original",
                GalleryItemStatus.RUNNING,
                GalleryExportRenderMode.ADAPTIVE_BLOCKS,
                false,
            ),
            Case(
                "failed result stays original",
                GalleryItemStatus.FAILED,
                GalleryExportRenderMode.FIXED_BLOCKS,
                false,
            ),
            Case(
                "canceled result stays original",
                GalleryItemStatus.CANCELED,
                GalleryExportRenderMode.ADAPTIVE_BLOCKS,
                false,
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                galleryResultUsesTranslatedPreview(case.status, case.renderMode),
            )
        }
    }

    @Test
    fun translatedPreviewCache_contractIsTableDriven() {
        val store = sourceFile(
            "src/main/java/dev/clickn/translate/gallery/GalleryTranslatedPreviewStore.kt"
        ).readText()
        val worker = sourceFile(
            "src/main/java/dev/clickn/translate/gallery/GalleryTranslationWorker.kt"
        ).readText()
        val repository = sourceFile(
            "src/main/java/dev/clickn/translate/gallery/GalleryTranslationRepository.kt"
        ).readText()
        val exporter = sourceFile(
            "src/main/java/dev/clickn/translate/gallery/GalleryTranslationExporter.kt"
        ).readText()

        val cleanup = repository.substringAfter("private suspend fun removeTask(").substringBefore("private suspend fun importImage")
        val deletedId = cleanup.substringAfter("dao.deleteTask(", "").substringBefore(')').takeIf { it.isNotBlank() }

        data class Case(val name: String, val actual: Boolean)

        listOf(
            Case(
                "preview files use the rebuildable app cache",
                store.contains("File(context.cacheDir, CACHE_ROOT)"),
            ),
            Case(
                "preview cache keeps text readable with high quality JPEG",
                store.contains("Bitmap.CompressFormat.JPEG") &&
                    store.contains("const val JPEG_QUALITY = 90"),
            ),
            Case(
                "floating window rendering is skipped before any cache write",
                store.indexOf("GalleryExportRenderMode.UNSUPPORTED_FLOATING") <
                    store.indexOf("writePreview("),
            ),
            Case(
                "missing cache can be rebuilt from saved source and segments",
                store.contains("imageDecoder.decode(item, checkpoint = { decodeContext.ensureActive() })") &&
                    store.contains("item.segmentsJson") &&
                    store.contains("renderer.render("),
            ),
            Case(
                "task deletion clears translated previews",
                deletedId != null && "translatedPreviewStore.deleteTask($deletedId)" in cleanup,
            ),
            Case(
                "worker publishes a preview only after its claimed result was committed",
                worker.indexOf("repository.completeItem(") <
                    worker.indexOf("translatedPreviewStore.storeTranslatedPreview(") &&
                    worker.contains("item = completed"),
            ),
            Case(
                "preview failures are isolated from translation completion",
                store.contains("private suspend fun <T> safely(") &&
                    store.contains("Gallery translated preview %s failed"),
            ),
            Case(
                "full resolution export does not reuse preview cache",
                !exporter.contains("GalleryTranslatedPreviewStore"),
            ),
        ).forEach { case ->
            assertEquals(case.name, true, case.actual)
        }
    }

    private fun sourceFile(path: String): File =
        listOf(File(path), File("app", path)).firstOrNull(File::isFile)
            ?: error("Source file not found: $path")
}
