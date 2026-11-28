package dev.clickn.translate.ocr

import dev.clickn.translate.data.MergeStrength
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.translate.PageTranslationGroupingPolicy

internal object OcrMergePresentationPolicy {
    fun deferGeometricMerge(renderMode: RenderMode, mergeAdjacentBlocks: Boolean, mergeStrength: MergeStrength) =
        PageTranslationGroupingPolicy.shouldMergeAll(renderMode, mergeAdjacentBlocks, mergeStrength)
}
