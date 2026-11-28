package dev.clickn.translate.translate

import android.graphics.Rect
import dev.clickn.translate.data.MergeStrength
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.ocr.TextBlock

internal data class PageTranslationUnit(
    val blockIndex: Int,
    val sourceText: String,
    val geometry: DialogueGeometry = DialogueGeometry(0, 0, 0, 0),
    val blockIndexes: List<Int> = listOf(blockIndex),
)

internal data class DialogueGeometry(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val area: Long get() = areaOf(left, top, right, bottom)

    fun intersectionArea(other: DialogueGeometry): Long =
        areaOf(maxOf(left, other.left), maxOf(top, other.top), minOf(right, other.right), minOf(bottom, other.bottom))

    companion object {
        fun from(rect: Rect): DialogueGeometry = DialogueGeometry(rect.left, rect.top, rect.right, rect.bottom)

        private fun areaOf(left: Int, top: Int, right: Int, bottom: Int): Long {
            val width = right.toLong() - left
            val height = bottom.toLong() - top
            if (width <= 0 || height <= 0) return 0
            return if (width > Long.MAX_VALUE / height) Long.MAX_VALUE else width * height
        }
    }
}

internal data class PageTranslationRowUpdate(val blockIndex: Int, val text: String)

internal fun planPageTranslationUnits(
    blocks: List<TextBlock>,
    presentation: RenderMode = RenderMode.BLOCKS,
    mergeAdjacentBlocks: Boolean = false,
    mergeStrength: MergeStrength = MergeStrength.STANDARD,
): List<PageTranslationUnit> {
    val units = blocks.mapIndexed { index, block ->
        PageTranslationUnit(index, FloatingWindowSingleLineTextPolicy.normalize(block.text), DialogueGeometry.from(block.boundingBox))
    }
    if (!PageTranslationGroupingPolicy.shouldMergeAll(presentation, mergeAdjacentBlocks, mergeStrength)) return units
    val nonblank = units.filter { it.sourceText.isNotBlank() }
    if (nonblank.isEmpty()) return emptyList()
    return listOf(PageTranslationUnit(
        blockIndex = 0,
        sourceText = nonblank.joinToString(" ") { it.sourceText.trim() },
        geometry = DialogueGeometry(
            nonblank.minOf { it.geometry.left }, nonblank.minOf { it.geometry.top },
            nonblank.maxOf { it.geometry.right }, nonblank.maxOf { it.geometry.bottom },
        ),
        blockIndexes = nonblank.map { it.blockIndex },
    ))
}

internal object PageTranslationGroupingPolicy {
    fun shouldMergeAll(presentation: RenderMode, mergeAdjacentBlocks: Boolean, mergeStrength: MergeStrength): Boolean =
        mergeAdjacentBlocks && mergeStrength == MergeStrength.ALL && presentation == RenderMode.FLOATING_WINDOW
}

internal fun pageTranslationRowUpdates(translatedText: String, unit: PageTranslationUnit): List<PageTranslationRowUpdate> =
    listOf(PageTranslationRowUpdate(unit.blockIndex, translatedText))
