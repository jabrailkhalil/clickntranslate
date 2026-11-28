package dev.clickn.translate.ocr

internal object MangaBubbleDetectionPostprocessor {
    const val DEFAULT_CONFIDENCE_THRESHOLD = 0.30f
    const val DEFAULT_DUPLICATE_IOU_THRESHOLD = 0.90f
    internal const val MIN_BOX_SIDE_PX = 4f

    enum class Kind(val modelLabel: Long) {
        BUBBLE(0), TEXT_BUBBLE(1), TEXT_FREE(2);

        companion object {
            fun fromModelLabel(label: Long): Kind? = when (label) {
                0L -> BUBBLE
                1L -> TEXT_BUBBLE
                2L -> TEXT_FREE
                else -> null
            }
        }
    }

    data class Detection(
        val confidence: Float,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val kind: Kind = Kind.BUBBLE,
    )

    fun process(
        imageWidth: Int, imageHeight: Int, labels: LongArray, boxes: Array<FloatArray>, scores: FloatArray,
        confidenceThreshold: Float = DEFAULT_CONFIDENCE_THRESHOLD,
        duplicateIouThreshold: Float = DEFAULT_DUPLICATE_IOU_THRESHOLD,
    ): List<Detection> = select(imageWidth, imageHeight, labels, boxes, scores, confidenceThreshold, duplicateIouThreshold, true)

    fun processAll(
        imageWidth: Int, imageHeight: Int, labels: LongArray, boxes: Array<FloatArray>, scores: FloatArray,
        confidenceThreshold: Float = DEFAULT_CONFIDENCE_THRESHOLD,
        duplicateIouThreshold: Float = DEFAULT_DUPLICATE_IOU_THRESHOLD,
    ): List<Detection> = select(imageWidth, imageHeight, labels, boxes, scores, confidenceThreshold, duplicateIouThreshold, false)

    private fun select(
        width: Int, height: Int, labels: LongArray, boxes: Array<FloatArray>, scores: FloatArray,
        minScore: Float, maxIou: Float, bubblesOnly: Boolean,
    ): List<Detection> {
        require(width > 0 && height > 0 && minScore in 0f..1f && maxIou > 0f && maxIou <= 1f)
        val candidates = ArrayList<Detection>()
        for (index in 0 until minOf(labels.size, scores.size, boxes.size)) {
            val score = scores[index]
            if (!score.isFinite() || score < minScore) continue
            val kind = Kind.fromModelLabel(labels[index]) ?: continue
            if (bubblesOnly && kind != Kind.BUBBLE) continue
            val box = boxes[index]
            if (box.size < 4) continue
            val left = box[0].coerceIn(0f, width.toFloat())
            val top = box[1].coerceIn(0f, height.toFloat())
            val right = box[2].coerceIn(0f, width.toFloat())
            val bottom = box[3].coerceIn(0f, height.toFloat())
            if (right - left >= MIN_BOX_SIDE_PX && bottom - top >= MIN_BOX_SIDE_PX) {
                candidates.add(Detection(score, left, top, right, bottom, kind))
            }
        }

        candidates.sortByDescending { it.confidence }
        var accepted = 0
        for (candidate in candidates) {
            var duplicate = false
            for (i in 0 until accepted) {
                val prior = candidates[i]
                if (candidate.kind == prior.kind && intersectionOverUnion(candidate, prior) >= maxIou) {
                    duplicate = true
                    break
                }
            }
            if (!duplicate) candidates[accepted++] = candidate
        }
        if (accepted < candidates.size) candidates.subList(accepted, candidates.size).clear()
        return candidates
    }

    private fun intersectionOverUnion(a: Detection, b: Detection): Float {
        val width = minOf(a.right, b.right) - maxOf(a.left, b.left)
        val height = minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)
        if (width <= 0f || height <= 0f) return 0f
        val intersection = width * height
        val total = (a.right - a.left) * (a.bottom - a.top) + (b.right - b.left) * (b.bottom - b.top)
        return intersection / (total - intersection)
    }
}
