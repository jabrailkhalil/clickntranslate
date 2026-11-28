package dev.clickn.translate.ocr

import android.graphics.Bitmap
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings

/** A recognition session owns its native resources. The caller owns the supplied, already cropped bitmap. */
interface OcrEngine : AutoCloseable {
    suspend fun recognize(bitmap: Bitmap, kind: OcrEngineKind = OcrEngineKind.ML_KIT_AUTO): List<TextBlock>

    /** Settings-aware providers receive the same immutable snapshot for every pass over this capture. */
    suspend fun recognize(
        bitmap: Bitmap,
        kind: OcrEngineKind,
        settings: Settings,
    ): List<TextBlock> = recognize(bitmap, kind)

    override fun close()
}

/** Signals the model-install flow to the capture service. */
class ModelNotReadyException(message: String) : RuntimeException(message)
