// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.service

import android.graphics.Rect
import dev.clickn.translate.data.MergeStrength
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.ocr.sortTextBlocksForReading
import dev.clickn.translate.translate.planPageTranslationUnits
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class TranslationVisualPipelineWiringTest {
    @Test
    fun visualContext_tableDrivenReachesEveryImageBackedTranslationPipeline() {
        data class Case(
            val name: String,
            val path: String,
            val requiredMarkers: List<String>,
        )

        listOf(
            Case(
                name = "realtime capture",
                path = "app/src/main/java/dev/clickn/translate/service/CaptureService.kt",
                requiredMarkers = listOf(
                    "origin = \"realtime-${'$'}diagId\"",
                    "val translationRequestSettings = prepareVisualTranslationSettings(",
                ),
            ),
            Case(
                name = "word select",
                path = "app/src/main/java/dev/clickn/translate/service/CaptureService.kt",
                requiredMarkers = listOf(
                    "origin = \"word-select-${'$'}diagId\"",
                    "settings = translationRequestSettings",
                ),
            ),
            Case(
                name = "gallery batch",
                path = "app/src/main/java/dev/clickn/translate/gallery/GalleryTranslationWorker.kt",
                requiredMarkers = listOf(
                    "origin = \"gallery-${'$'}{item.id}\"",
                    "visualPreparation.settings",
                ),
            ),
            Case(
                name = "OpenAI dictionary",
                path = "app/src/main/java/dev/clickn/translate/translate/OpenAiTranslator.kt",
                requiredMarkers = listOf(
                    "buildOpenAiUserContent(",
                    "visualContext = session.visualContext(settings)",
                ),
            ),
            Case(
                name = "image permission for requests and dictionary lookups",
                path = "app/src/main/java/dev/clickn/translate/translate/RemoteLlmSession.kt",
                requiredMarkers = listOf(
                    "settings.translatorEngine == family.engine",
                    "TranslationVisualContextPolicy.shouldPrepare(settings)",
                    "val settings = forRequest(supplied)",
                ),
            ),
            Case(
                name = "OpenAI page visual order contract",
                path = "app/src/main/java/dev/clickn/translate/translate/RemoteLlmSession.kt",
                requiredMarkers = listOf(
                    "VisualTranslationPromptPolicy.buildSystemSuffix(",
                    "VisualTranslationResponsePolicy.validateAndNormalize(",
                    "parsed.orderedIds",
                ),
            ),
            Case(
                name = "Anthropic dictionary",
                path = "app/src/main/java/dev/clickn/translate/translate/AnthropicTranslator.kt",
                requiredMarkers = listOf(
                    "override suspend fun translateWord",
                    "visualContext = session.visualContext(settings)",
                ),
            ),
            Case(
                name = "Anthropic page visual order contract",
                path = "app/src/main/java/dev/clickn/translate/translate/RemoteLlmSession.kt",
                requiredMarkers = listOf(
                    "VisualTranslationPromptPolicy.buildSystemSuffix(",
                    "VisualTranslationResponsePolicy.validateAndNormalize(",
                    "parsed.orderedIds",
                ),
            ),
        ).forEach { case ->
            val source = source(case.path)
            case.requiredMarkers.forEach { marker ->
                assertTrue("${case.name}: $marker", source.contains(marker))
            }
        }
    }

    @Test
    fun mergeAll_ordersByRecognizedGeometryWithoutChangingOrdinaryPresentations() {
        fun block(name: String, x: Int, y: Int) = TextBlock(name, Rect().apply {
            left = x; top = y; right = x + 30; bottom = y + 60
        }, layoutOrientation = TextOrientation.VERTICAL_RTL)
        val captured = listOf(block("left bottom", 10, 160), block("right top", 150, 10),
            block("left top", 10, 10), block("right bottom", 150, 160))
        val reading = TextOrientation.VERTICAL_RTL
        val recognized = sortTextBlocksForReading(captured, reading)
        assertEquals(listOf("right top", "right bottom", "left top", "left bottom"), recognized.map { it.text })
        val merged = Settings(renderMode = RenderMode.FLOATING_WINDOW, mergeAdjacentBlocks = true, mergeStrength = MergeStrength.ALL)
        for (ordinary in listOf(merged.copy(renderMode = RenderMode.BLOCKS), merged.copy(mergeAdjacentBlocks = false),
            merged.copy(mergeStrength = MergeStrength.STANDARD))) {
            assertSame(recognized, captureVisualReadingOrder(recognized, reading, ordinary))
        }
        val page = captureVisualReadingOrder(recognized, reading, merged)
        val units = planPageTranslationUnits(page, merged.renderMode, merged.mergeAdjacentBlocks, merged.mergeStrength)
        assertEquals(listOf("right top", "left top", "right bottom", "left bottom"), page.map { it.text })
        assertEquals("right top left top right bottom left bottom", units.single().sourceText)
    }

    @Test
    fun wordSelect_preparesExactCropBeforeItIsRecycled() {
        val source = source("app/src/main/java/dev/clickn/translate/service/CaptureService.kt")
        val start = source.indexOf("origin = \"word-select-${'$'}diagId\"")
        val recycled = source.indexOf("cropped.recycle()", startIndex = start)
        val translated = source.indexOf("settings = translationRequestSettings", startIndex = recycled)

        assertTrue(start >= 0)
        assertTrue(recycled > start)
        assertTrue(translated > recycled)
    }

    private fun source(path: String): String = listOf(
        File("../$path"),
        File(path),
    ).firstOrNull(File::isFile)?.readText() ?: error("Source not found: $path")
}
