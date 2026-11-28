package dev.clickn.translate.capture

import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.sortTextBlocksForMergedPage
import dev.clickn.translate.ocr.sortTextBlocksForReading
import dev.clickn.translate.translate.PageTranslationGroupingPolicy
import dev.clickn.translate.translate.planPageTranslationUnits

internal fun wordSelectOcrSettings(settings: Settings, extractTextOnly: Boolean): Settings =
    if (extractTextOnly && settings.renderMode != RenderMode.FLOATING_WINDOW) {
        settings.copy(renderMode = RenderMode.FLOATING_WINDOW)
    } else settings

internal fun extractedCardText(blocks: List<TextBlock>, settings: Settings): String {
    if (blocks.isEmpty()) return ""
    val card = RenderMode.FLOATING_WINDOW
    val merge = settings.mergeAdjacentBlocks
    val strength = settings.mergeStrength
    val readingOrder = if (PageTranslationGroupingPolicy.shouldMergeAll(card, merge, strength)) {
        sortTextBlocksForMergedPage(blocks)
    } else {
        sortTextBlocksForReading(blocks)
    }
    val units = planPageTranslationUnits(readingOrder, card, merge, strength)
    return buildString {
        for (unit in units) {
            val text = unit.sourceText.trim()
            if (text.isEmpty()) continue
            if (isNotEmpty()) append('\n')
            append(text)
        }
    }
}

internal data class WordSelectCapturePlan(
    val saveLastSelection: Boolean,
    val useTranslationCard: Boolean,
    val captureRegionOverride: CaptureRegion?,
    val extractTextOnly: Boolean = false,
)

internal fun wordSelectCapturePlan(
    rememberLastSelection: Boolean,
    useTranslationCard: Boolean,
    selectedRegion: CaptureRegion,
    extractTextOnly: Boolean = false,
): WordSelectCapturePlan {
    val inCard = extractTextOnly || useTranslationCard
    return WordSelectCapturePlan(rememberLastSelection, inCard, if (inCard) null else selectedRegion, extractTextOnly)
}

internal fun wordSelectRecognizedText(orderedTexts: List<String>, extractTextOnly: Boolean): String {
    if (!extractTextOnly) return orderedTexts.joinToString(" ") { it.trim() }.trim()
    return buildString {
        for (block in orderedTexts) {
            val text = block.trim()
            if (text.isEmpty()) continue
            if (isNotEmpty()) append('\n')
            append(text)
        }
    }
}
