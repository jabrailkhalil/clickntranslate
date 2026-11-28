package dev.clickn.translate.ocr

internal enum class BubbleShapeMaskQuality(val shapePatchRejectionReason: String?) {
    TRUSTED(null),
    APPROXIMATE("APPROXIMATE_MODEL_MASK"),
    REJECTED("REJECTED_MODEL_MASK");

    val supportsShapePatch: Boolean get() = this == TRUSTED

    companion object {
        fun fromDetectorDecision(accepted: Boolean, reason: String): BubbleShapeMaskQuality = when {
            !accepted -> REJECTED
            reason == "accepted_ellipse_fallback" -> APPROXIMATE
            else -> TRUSTED
        }
    }
}
