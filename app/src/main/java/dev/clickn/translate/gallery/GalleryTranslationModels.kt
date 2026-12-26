package dev.clickn.translate.gallery

import android.graphics.Rect
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.ocr.TextRegionGranularity
import kotlinx.serialization.Serializable

/** Names and order are part of the task database and of the WorkManager retry format. */
enum class GalleryTaskStatus {
    QUEUED, RUNNING, WAITING_RETRY, PARTIAL, SUCCEEDED, FAILED, CANCELED;

    internal val canRun: Boolean get() = this == QUEUED || this == RUNNING || this == WAITING_RETRY
    internal val canRetryFailures: Boolean get() = this == PARTIAL || this == FAILED || this == CANCELED
}

enum class GalleryItemStatus { QUEUED, RUNNING, SUCCEEDED, FAILED, CANCELED }

@Serializable
data class GalleryRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun toAndroidRect() = Rect(left, top, right, bottom)

    companion object {
        fun from(rect: Rect) = GalleryRect(rect.left, rect.top, rect.right, rect.bottom)
    }
}

/** Persisted coordinates always refer to the processed image. Older JSON lacks optional OCR metadata. */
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
    internal fun toRecognizedBlock(): TextBlock {
        val direction = TextOrientation.entries.find { it.name == layoutOrientation }
        val kind = TextRegionGranularity.entries.find { it.name == regionGranularity }
        return TextBlock(sourceText, boundingBox.toAndroidRect(), confidence = confidence, recognizedLanguage = recognizedLanguage,
            sourceBoxes = sourceBoxes.map { it.toAndroidRect() }, layoutOrientation = direction, bubbleGroupId = bubbleGroupId,
            regionId = regionId, parentRegionId = parentRegionId, regionGranularity = kind ?: TextRegionGranularity.UNKNOWN,
            presentationRotationDegrees = presentationRotationDegrees)
    }

    companion object {
        fun from(block: TextBlock, translation: String?): GalleryTranslationSegment {
            val region = GalleryRect.from(block.boundingBox)
            val parts = if (block.sourceBoxes.isEmpty()) listOf(region) else block.sourceBoxes.map(GalleryRect::from)
            val direction = block.layoutOrientation?.name.takeUnless { it == TextOrientation.UNKNOWN.name }
            val score = if (block.confidence.isFinite()) block.confidence else 0f
            return GalleryTranslationSegment(block.text, translation.orEmpty(), region, parts, score, block.recognizedLanguage,
                direction, block.bubbleGroupId, block.regionId, block.parentRegionId, block.regionGranularity.name,
                block.presentationRotationDegrees)
        }
    }
}

data class GalleryTaskProgress(
    val total: Int,
    val succeeded: Int,
    val failed: Int,
    val canceled: Int = 0,
    /** Failed rows can still have translated segments and can be retried. */
    val partial: Int = 0,
) {
    val completed get() = succeeded + failed
}

data class GalleryPreparedTask(
    val id: String,
    val sourceLang: String,
    val targetLang: String,
    val ocrEngine: OcrEngineKind,
    val translatorEngine: TranslatorEngine,
    val imageCount: Int,
    val automatic: AutoOcrSettings = AutoOcrSettings(),
)
