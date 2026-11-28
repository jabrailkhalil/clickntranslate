package dev.clickn.translate.ocr

import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.roundToInt

internal object BubbleSegmentationPostprocessor {
    const val DEFAULT_CONFIDENCE_THRESHOLD = 0.35f
    const val DEFAULT_IOU_THRESHOLD = 0.45f
    const val DEFAULT_MASK_THRESHOLD_LOGIT = 0f
    const val DEFAULT_MAX_DETECTIONS = 64

    data class Letterbox(
        val sourceWidth: Int,
        val sourceHeight: Int,
        val inputSize: Int,
        val scale: Float,
        val scaledWidth: Int,
        val scaledHeight: Int,
        val padLeft: Int,
        val padTop: Int,
    ) {
        companion object {
            fun create(sourceWidth: Int, sourceHeight: Int, inputSize: Int): Letterbox {
                require(sourceWidth > 0 && sourceHeight > 0 && inputSize > 0)
                val scale = inputSize.toFloat() / maxOf(sourceWidth, sourceHeight)
                val width = (sourceWidth * scale).roundToInt().coerceIn(1, inputSize)
                val height = (sourceHeight * scale).roundToInt().coerceIn(1, inputSize)
                return Letterbox(sourceWidth, sourceHeight, inputSize, scale, width, height, (inputSize - width) / 2, (inputSize - height) / 2)
            }
        }
    }

    data class Detection(
        val confidence: Float,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val maskCoefficients: FloatArray,
    )

    data class InstanceMask(
        val left: Int, val top: Int, val width: Int, val height: Int, val pixels: BooleanArray,
    ) {
        init {
            require(width >= 0 && height >= 0 && width.toLong() * height == pixels.size.toLong())
        }
        val right get() = left + width
        val bottom get() = top + height
        fun contains(x: Int, y: Int): Boolean =
            x >= left && x < right && y >= top && y < bottom && pixels[(y - top) * width + x - left]
    }

    data class Result(val detections: List<Detection>, val instanceMasks: List<InstanceMask>, val unionMask: BooleanArray)

    fun process(
        detectionOutput: FloatArray,
        anchorCount: Int,
        prototypeOutput: FloatArray,
        prototypeWidth: Int,
        prototypeHeight: Int,
        maskChannelCount: Int,
        letterbox: Letterbox,
        confidenceThreshold: Float = DEFAULT_CONFIDENCE_THRESHOLD,
        iouThreshold: Float = DEFAULT_IOU_THRESHOLD,
        maskThresholdLogit: Float = DEFAULT_MASK_THRESHOLD_LOGIT,
        maxDetections: Int = DEFAULT_MAX_DETECTIONS,
    ): Result {
        require(anchorCount > 0 && maskChannelCount > 0 && prototypeWidth > 0 && prototypeHeight > 0)
        require((5L + maskChannelCount) * anchorCount == detectionOutput.size.toLong())
        val planeSize = prototypeWidth.toLong() * prototypeHeight
        require(planeSize <= Int.MAX_VALUE && planeSize * maskChannelCount == prototypeOutput.size.toLong())
        val canvasSize = letterbox.sourceWidth.toLong() * letterbox.sourceHeight
        require(canvasSize in 1..Int.MAX_VALUE.toLong())
        val union = BooleanArray(canvasSize.toInt())
        val candidates = decodeDetections(detectionOutput, anchorCount, maskChannelCount, letterbox, confidenceThreshold)
        val detections = nonMaxSuppression(candidates, iouThreshold, maxDetections)
        if (detections.isEmpty()) return Result(detections, emptyList(), union)

        val logits = FloatArray(planeSize.toInt())
        val xs = SamplingAxis(letterbox.sourceWidth, letterbox.scale, letterbox.padLeft, letterbox.inputSize, prototypeWidth)
        val ys = SamplingAxis(letterbox.sourceHeight, letterbox.scale, letterbox.padTop, letterbox.inputSize, prototypeHeight)
        val instances = ArrayList<InstanceMask>(detections.size)
        for (box in detections) {
            logits.fill(0f)
            for (channel in box.maskCoefficients.indices) {
                val weight = box.maskCoefficients[channel]
                if (weight == 0f) continue
                val start = channel * logits.size
                for (pixel in logits.indices) logits[pixel] += weight * prototypeOutput[start + pixel]
            }

            val left = floor(box.left).toInt()
            val top = floor(box.top).toInt()
            val right = ceil(box.right).toInt()
            val bottom = ceil(box.bottom).toInt()
            val width = right - left
            val height = bottom - top
            val pixels = BooleanArray(width * height)
            var local = 0
            for (y in top until bottom) {
                val upper = ys.base[y] * prototypeWidth
                val lower = minOf(ys.base[y] + 1, prototypeHeight - 1) * prototypeWidth
                val fy = ys.fraction[y]
                val row = y * letterbox.sourceWidth
                for (x in left until right) {
                    val first = xs.base[x]
                    val second = minOf(first + 1, prototypeWidth - 1)
                    if (interpolate(logits, upper, lower, first, second, xs.fraction[x], fy) > maskThresholdLogit) {
                        pixels[local] = true
                        union[row + x] = true
                    }
                    local++
                }
            }
            instances.add(InstanceMask(left, top, width, height, pixels))
        }
        return Result(detections, instances, union)
    }

    internal fun decodeDetections(
        detectionOutput: FloatArray, anchorCount: Int, maskChannelCount: Int, letterbox: Letterbox, confidenceThreshold: Float,
    ): List<Detection> {
        val result = ArrayList<Detection>()
        for (i in 0 until anchorCount) {
            val confidence = detectionOutput[4 * anchorCount + i]
            if (confidence < confidenceThreshold || !confidence.isFinite()) continue
            val cx = detectionOutput[i]
            val cy = detectionOutput[anchorCount + i]
            val width = detectionOutput[2 * anchorCount + i]
            val height = detectionOutput[3 * anchorCount + i]
            if (!cx.isFinite() || !cy.isFinite() || !width.isFinite() || !height.isFinite()) continue
            val left = ((cx - width / 2 - letterbox.padLeft) / letterbox.scale).coerceIn(0f, letterbox.sourceWidth.toFloat())
            val right = ((cx + width / 2 - letterbox.padLeft) / letterbox.scale).coerceIn(0f, letterbox.sourceWidth.toFloat())
            val top = ((cy - height / 2 - letterbox.padTop) / letterbox.scale).coerceIn(0f, letterbox.sourceHeight.toFloat())
            val bottom = ((cy + height / 2 - letterbox.padTop) / letterbox.scale).coerceIn(0f, letterbox.sourceHeight.toFloat())
            if (right - left < 2f || bottom - top < 2f) continue
            val coefficients = FloatArray(maskChannelCount) { channel -> detectionOutput[(5 + channel) * anchorCount + i] }
            result.add(Detection(confidence, left, top, right, bottom, coefficients))
        }
        return result
    }

    internal fun nonMaxSuppression(candidates: List<Detection>, iouThreshold: Float, maxDetections: Int): List<Detection> {
        if (maxDetections <= 0 || candidates.isEmpty()) return emptyList()
        val result = ArrayList<Detection>(minOf(candidates.size, maxDetections))
        for (box in candidates.sortedByDescending { it.confidence }) {
            if (result.none { intersectionOverUnion(box, it) > iouThreshold }) {
                result.add(box)
                if (result.size == maxDetections) break
            }
        }
        return result
    }

    private fun intersectionOverUnion(a: Detection, b: Detection): Float {
        val width = (minOf(a.right, b.right) - maxOf(a.left, b.left)).coerceAtLeast(0f)
        val height = (minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)).coerceAtLeast(0f)
        val intersection = width * height
        val area = (a.right - a.left) * (a.bottom - a.top) + (b.right - b.left) * (b.bottom - b.top)
        val union = area - intersection
        return if (union > 0f) intersection / union else 0f
    }

    internal fun bilinearSample(values: FloatArray, width: Int, height: Int, x: Float, y: Float): Float {
        require(width > 0 && height > 0 && width.toLong() * height == values.size.toLong())
        val px = x.coerceIn(0f, (width - 1).toFloat())
        val py = y.coerceIn(0f, (height - 1).toFloat())
        val i = px.toInt()
        val j = py.toInt()
        return interpolate(values, j * width, minOf(j + 1, height - 1) * width, i, minOf(i + 1, width - 1), px - i, py - j)
    }

    private fun interpolate(values: FloatArray, upper: Int, lower: Int, first: Int, second: Int, x: Float, y: Float): Float {
        val a = values[upper + first] * (1f - x) + values[upper + second] * x
        val b = values[lower + first] * (1f - x) + values[lower + second] * x
        return a * (1f - y) + b * y
    }

    // Pixel-center mapping from the source image to the model's prototype grid is shared by all masks.
    private class SamplingAxis(size: Int, scale: Float, padding: Int, input: Int, prototype: Int) {
        val base = IntArray(size)
        val fraction = FloatArray(size)
        init {
            for (i in 0 until size) {
                val pixel = (((i + 0.5f) * scale + padding) * prototype / input - 0.5f).coerceIn(0f, (prototype - 1).toFloat())
                base[i] = pixel.toInt()
                fraction[i] = pixel - base[i]
            }
        }
    }
}
