package dev.clickn.translate.ocr

import kotlin.math.ceil

internal object PaddleRecognitionCropPolicy {
    data class Bounds(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        val width: Int get() = right - left
        val height: Int get() = bottom - top

        fun contains(x: Int, y: Int) = x >= left && x < right && y >= top && y < bottom
    }

    private const val MAX_CROP_PIXELS = 1_000_000L

    class Budget {
        private var remainingAttempts = 4
        private var remainingPixels = MAX_CROP_PIXELS

        fun reserve(width: Int, height: Int): Boolean {
            if (remainingAttempts == 0 || width <= 0 || height <= 0) return false
            val pixels = width.toLong() * height
            if (pixels > remainingPixels) return false
            remainingPixels -= pixels
            remainingAttempts--
            return true
        }
    }

    fun shouldRefine(score: Float) = score > 0f && score < 0.7f

    fun accept(originalScore: Float, candidateScore: Float) =
        shouldRefine(originalScore) && candidateScore in 0.75f..1f && candidateScore >= originalScore + 0.1f

    fun propose(width: Int, height: Int, argb: IntArray, support: Bounds): Bounds? {
        val size = width.toLong() * height
        if (width <= 0 || height <= 0 || width < height * 1.5 || size > MAX_CROP_PIXELS || size != argb.size.toLong() ||
            support.left < 0 || support.top < 0 || support.right > width || support.bottom > height ||
            support.left >= support.right || support.top >= support.bottom) return null

        val histogram = IntArray(256)
        val outsideHistogram = IntArray(256)
        val ink = ByteArray(argb.size)
        var sum = 0L
        for (y in 0 until height) {
            val row = y * width
            for (x in 0 until width) {
                val pixel = row + x
                val level = luminance(argb[pixel])
                ink[pixel] = level.toByte()
                histogram[level]++
                if (!support.contains(x, y)) outsideHistogram[level]++
                sum += level
            }
        }
        // Choose the Otsu split over all pixels, then infer polarity outside OCR support.
        var lowerCount = 0
        var lowerSum = 0L
        var threshold = 0
        var bestSeparation = -1.0
        var darkPixels = 0
        var separation = 0.0
        for (level in 0 until 255) {
            if (histogram[level] == 0) continue
            lowerCount += histogram[level]
            lowerSum += level.toLong() * histogram[level]
            val upperCount = argb.size - lowerCount
            if (upperCount == 0) break
            val difference = (sum - lowerSum).toDouble() / upperCount - lowerSum.toDouble() / lowerCount
            val score = lowerCount.toDouble() * upperCount * difference * difference
            if (score > bestSeparation) {
                threshold = level
                bestSeparation = score
                separation = difference
                darkPixels = lowerCount
            }
        }
        if (separation < 64.0) return null
        val outside = argb.size - (support.right - support.left) * (support.bottom - support.top)
        if (outside == 0) return null
        var outsideDark = 0
        for (level in 0..threshold) outsideDark += outsideHistogram[level]
        val darkInk = outsideDark <= outside - outsideDark
        val foreground = if (darkInk) darkPixels else argb.size - darkPixels
        if (foreground < 16 || foreground > argb.size - foreground) return null
        for (i in ink.indices) {
            ink[i] = if (((ink[i].toInt() and 255) <= threshold) == darkInk) 1 else 0
        }

        // Only border-connected ink needs a flood fill. Interior marks all contribute to the crop.
        var border = IntArray(minOf(foreground, 256))
        var count = 0
        fun visit(pixel: Int) {
            if (ink[pixel].toInt() == 1) {
                ink[pixel] = 0
                if (count == border.size) border = border.copyOf(minOf(foreground.toLong(), 2L * count).toInt())
                border[count++] = pixel
            }
        }
        for (x in 0 until width) {
            visit(x)
            visit(argb.size - width + x)
        }
        for (y in 1 until height - 1) {
            visit(y * width)
            visit(y * width + width - 1)
        }
        while (count > 0) {
            val pixel = border[--count]
            val x = pixel % width
            val y = pixel / width
            if (support.contains(x, y)) return null
            if (x > 0) visit(pixel - 1)
            if (x + 1 < width) visit(pixel + 1)
            if (y > 0) {
                visit(pixel - width)
                if (x > 0) visit(pixel - width - 1)
                if (x + 1 < width) visit(pixel - width + 1)
            }
            if (y + 1 < height) {
                visit(pixel + width)
                if (x > 0) visit(pixel + width - 1)
                if (x + 1 < width) visit(pixel + width + 1)
            }
        }
        var left = support.left
        var right = support.right
        var top = support.top
        var bottom = support.bottom
        var retained = 0
        for (y in 1 until height - 1) {
            val start = y * width
            for (x in 1 until width - 1) {
                if (ink[start + x].toInt() == 0) continue
                retained++
                left = minOf(left, x)
                right = maxOf(right, x + 1)
                top = minOf(top, y)
                bottom = maxOf(bottom, y + 1)
            }
        }
        if (retained < 16) return null
        val padding = ceil((bottom - top) * 0.05f).toInt()
        top = maxOf(0, top - padding)
        bottom = minOf(height, bottom + padding)
        if (bottom - top < height * 0.55f || bottom - top > height * 0.90f) return null
        left = maxOf(0, left - padding)
        right = minOf(width, right + padding)
        if (right - left < width * 0.75f) return null
        return Bounds(left, top, right, bottom)
    }

    private fun luminance(argb: Int): Int =
        (((argb ushr 16 and 255) * 299) + ((argb ushr 8 and 255) * 587) + (argb and 255) * 114 + 500) / 1000
}
