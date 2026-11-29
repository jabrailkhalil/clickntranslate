// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.gallery

import android.graphics.Rect
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import kotlinx.serialization.Serializable

enum class GalleryTaskStatus {
    QUEUED,
    RUNNING,
    WAITING_RETRY,
    PARTIAL,
    SUCCEEDED,
    FAILED,
    CANCELED,
}

enum class GalleryItemStatus {
    QUEUED,
    RUNNING,
    SUCCEEDED,
    FAILED,
    CANCELED,
}

@Serializable
data class GalleryRect(
    val left: Int,
    val top: Int,
    val right: Int,
    val bottom: Int,
) {
    fun toAndroidRect(): Rect = Rect(left, top, right, bottom)

    companion object {
        fun from(rect: Rect): GalleryRect = GalleryRect(
            left = rect.left,
            top = rect.top,
            right = rect.right,
            bottom = rect.bottom,
        )
    }
}

@Serializable
data class GalleryTranslationSegment(
    val sourceText: String,
    val translatedText: String,
    val boundingBox: GalleryRect,
    val sourceBoxes: List<GalleryRect>,
    val confidence: Float,
    val recognizedLanguage: String? = null,
    val layoutOrientation: String? = null,
    val bubbleGroupId: Int? = null,
    val regionId: Int? = null,
    val parentRegionId: Int? = null,
    val regionGranularity: String? = null,
    val presentationRotationDegrees: Int = 0,
) {
    companion object {
        fun from(block: TextBlock, translation: String?): GalleryTranslationSegment =
            GalleryTranslationSegment(
                sourceText = block.text,
                translatedText = translation.orEmpty(),
                boundingBox = GalleryRect.from(block.boundingBox),
                sourceBoxes = block.sourceBoxes
                    .ifEmpty { listOf(block.boundingBox) }
                    .map(GalleryRect::from),
                // Some recognizers omit the score. Keep the recognized text JSON-serializable.
                confidence = block.confidence.takeIf(Float::isFinite) ?: 0f,
                recognizedLanguage = block.recognizedLanguage,
                layoutOrientation = block.layoutOrientation
                    ?.takeUnless { it == TextOrientation.UNKNOWN }
                    ?.name,
                bubbleGroupId = block.bubbleGroupId,
                regionId = block.regionId,
                parentRegionId = block.parentRegionId,
                regionGranularity = block.regionGranularity.name,
                presentationRotationDegrees = block.presentationRotationDegrees,
            )
    }
}

data class GalleryTaskProgress(
    val total: Int,
    val succeeded: Int,
    val failed: Int,
    val canceled: Int = 0,
    /** Subset of failed images with useful translated blocks; still eligible for retry. */
    val partial: Int = 0,
) {
    val completed: Int get() = succeeded + failed
}

data class GalleryPreparedTask(
    val id: String,
    val sourceLang: String,
    val targetLang: String,
    val ocrEngine: OcrEngineKind,
    val translatorEngine: TranslatorEngine,
    val imageCount: Int,
)
