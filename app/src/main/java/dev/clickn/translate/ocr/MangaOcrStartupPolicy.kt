package dev.clickn.translate.ocr

import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleDetectionProfile

internal data class MangaOcrInferenceWarmupPlan(
    val detectorWidth: Int,
    val detectorHeight: Int,
    val encoderRuns: Int,
    val decoderSteps: Int,
)

internal object MangaOcrStartupPolicy {
    private val unsupportedFileCharacters = Regex("[^A-Za-z0-9._-]")

    fun shouldPrewarm(selectedEngine: OcrEngineKind, modelInstalled: Boolean) =
        modelInstalled && selectedEngine == OcrEngineKind.MANGA_OCR_JA

    fun shouldRunInferenceWarmup(completed: Boolean) = !completed

    fun inferenceWarmupPlan(screenWidth: Int, screenHeight: Int): MangaOcrInferenceWarmupPlan {
        val width = if (screenWidth > 0) screenWidth else 1440
        val height = if (screenHeight > 0) screenHeight else 3200
        val detector = PaddleDetectionSizing.plan(width, height, PaddleDetectionProfile.FAST)
        return MangaOcrInferenceWarmupPlan(detector.targetWidth, detector.targetHeight, encoderRuns = 2, decoderSteps = 1)
    }

    fun optimizedCacheFileName(
        sourceFileName: String, sourceLength: Long, sourceLastModified: Long, runtimeSignature: String,
    ): String {
        val runtime = if (runtimeSignature.isEmpty()) "unknown" else unsupportedFileCharacters.replace(runtimeSignature, "_")
        return cachePrefix(sourceFileName) + "1-" + runtime + "-" + sourceLength.coerceAtLeast(0L) +
            "-" + sourceLastModified.coerceAtLeast(0L) + ".onnx"
    }

    fun isOptimizedCacheFileFor(sourceFileName: String, candidateFileName: String) =
        candidateFileName.startsWith(cachePrefix(sourceFileName))

    fun isReusableOptimizedCache(cacheLength: Long) = cacheLength > 0L

    private fun cachePrefix(fileName: String) = fileName.substringBeforeLast('.') + ".optimized-v"
}
