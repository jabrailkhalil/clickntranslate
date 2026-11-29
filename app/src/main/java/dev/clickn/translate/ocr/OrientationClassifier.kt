package dev.clickn.translate.ocr

import android.graphics.Bitmap
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import javax.inject.Inject
import javax.inject.Provider
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.Serializable
import timber.log.Timber

@Serializable
enum class TextOrientation { HORIZONTAL_LTR, HORIZONTAL_RTL, VERTICAL_RTL, VERTICAL_LTR, STACKED, UNKNOWN }

data class OrientationResult(val orientation: TextOrientation, val confidence: Float, val rawAngle: Int = 0,
                             val source: String)

interface OrientationClassifier {
    suspend fun classifyFromBitmap(bitmap: Bitmap): OrientationResult
    fun refineWithBoxes(prelim: OrientationResult, blocks: List<TextBlock>, bitmapW: Int, bitmapH: Int): OrientationResult
}

@Singleton
class HeuristicOrientationClassifier @Inject constructor() : OrientationClassifier {
    override suspend fun classifyFromBitmap(bitmap: Bitmap) =
        OrientationResult(TextOrientation.UNKNOWN, 0f, source = "heuristic-bitmap-na")

    override fun refineWithBoxes(prelim: OrientationResult, blocks: List<TextBlock>, bitmapW: Int, bitmapH: Int): OrientationResult {
        val evidence = BoxEvidence()
        for (block in blocks) {
            val r = block.boundingBox
            evidence.include(r.left, r.top, r.right, r.bottom)
        }
        return evidence.result().copy(rawAngle = prelim.rawAngle)
    }

    companion object {
        const val PORTRAIT_RATIO = 2f
        const val STRONG_VERTICAL_RATIO = 5f
        const val STRONG_VERTICAL_MIN_COUNT = 3

        @Suppress("UNUSED_PARAMETER")
        fun classifyByGeometry(rects: List<IntRect>, bitmapW: Int, bitmapH: Int): OrientationResult {
            val evidence = BoxEvidence()
            for (r in rects) evidence.include(r.left, r.top, r.right, r.bottom)
            return evidence.result()
        }
    }

    private class BoxEvidence {
        var count = 0
        var narrow = 0
        var tall = 0
        var wide = 0
        var stackCandidate = true
        var widths = 0.0
        var heights = 0.0
        var minX = Float.POSITIVE_INFINITY
        var maxX = Float.NEGATIVE_INFINITY
        var firstTop = Int.MAX_VALUE
        var lastTop = Int.MIN_VALUE
        var lastBottom = 0

        fun include(left: Int, top: Int, right: Int, bottom: Int) {
            val width = right.toLong() - left
            val height = bottom.toLong() - top
            count++
            if (height > width * STRONG_VERTICAL_RATIO) narrow++
            if (height > width * PORTRAIT_RATIO) tall++
            if (width > height * PORTRAIT_RATIO) wide++
            if (!stackCandidate) return
            stackCandidate = width.coerceAtLeast(1L).toFloat() / height.coerceAtLeast(1L) in 0.6f..1.6f
            widths += width
            heights += height
            val center = (left.toLong() + right) / 2f
            minX = minOf(minX, center)
            maxX = maxOf(maxX, center)
            firstTop = minOf(firstTop, top)
            if (top >= lastTop) { lastTop = top; lastBottom = bottom }
        }

        fun result(): OrientationResult {
            if (count < 2) return OrientationResult(TextOrientation.UNKNOWN, 0f, source = "heuristic-too-few-boxes")
            val heightSpan = (lastBottom.toLong() - firstTop).coerceAtLeast(1L)
            if (stackCandidate && count >= 3 && maxX - minX <= (widths / count).toFloat() * .5f &&
                heightSpan / (heights / count).toFloat() >= 3f) {
                return OrientationResult(TextOrientation.STACKED, .8f, source = "heuristic-boxes")
            }
            if (narrow >= STRONG_VERTICAL_MIN_COUNT) {
                return OrientationResult(TextOrientation.VERTICAL_RTL, .9f, source = "heuristic-strong-vertical")
            }
            val strength = maxOf(tall, wide).toFloat() / count
            val orientation = when {
                strength < .5f || tall == wide -> TextOrientation.UNKNOWN
                tall > wide -> TextOrientation.VERTICAL_RTL
                else -> TextOrientation.HORIZONTAL_LTR
            }
            return OrientationResult(orientation, strength, source = "heuristic-boxes")
        }
    }
}

@Singleton
class OrientationCoordinator @Inject constructor(
    private val heuristic: HeuristicOrientationClassifier,
    private val paddleDocOriProvider: Provider<PaddleDocOriClassifier>,
    private val paddleTextLineOriProvider: Provider<PaddleTextLineOrientationClassifier>,
) {
    suspend fun classifyPreOcr(bitmap: Bitmap): OrientationResult =
        optional("document") { paddleDocOriProvider.get().classifyFromBitmap(bitmap) }
            ?: heuristic.classifyFromBitmap(bitmap)

    suspend fun classifyPostOcr(bitmap: Bitmap, blocks: List<TextBlock>,
                                prelim: OrientationResult = OrientationResult(TextOrientation.UNKNOWN, 0f, 0, "post-ocr")): OrientationResult {
        val geometry = heuristic.refineWithBoxes(prelim, blocks, bitmap.width, bitmap.height)
        return when (geometry.orientation) {
            TextOrientation.VERTICAL_LTR, TextOrientation.VERTICAL_RTL -> geometry
            else -> optional("text line") { paddleTextLineOriProvider.get().classifyFromBlocks(bitmap, blocks) }
                ?.takeIf { it.rawAngle == 180 } ?: geometry
        }
    }

    private inline fun optional(name: String, infer: () -> OrientationResult?): OrientationResult? =
        try { infer() }
        catch (cancelled: CancellationException) { throw cancelled }
        catch (_: ModelNotReadyException) { null }
        catch (failure: Exception) { Timber.w(failure, "Orientation inference failed for %s", name); null }
        catch (missing: LinkageError) { Timber.w(missing, "Orientation runtime unavailable for %s", name); null }
}
