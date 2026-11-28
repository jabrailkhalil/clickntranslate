package dev.clickn.translate.capture

import java.util.Locale
import kotlin.math.abs

internal enum class CaptureCoordinateRelation {
    MATCH, ORIENTATION_MISMATCH, SCALED_SAME_ASPECT, ASPECT_RATIO_MISMATCH, INVALID
}

internal data class CaptureGeometryDiagnostic(
    val relation: CaptureCoordinateRelation,
    val frameWidth: Int,
    val frameHeight: Int,
    val overlayWidth: Int,
    val overlayHeight: Int,
    val scaleX: Float,
    val scaleY: Float,
) {
    fun toDiagString(): String = String.format(Locale.ROOT,
        "frame=%dx%d overlay=%dx%d relation=%s scale=(%.4f,%.4f)",
        frameWidth, frameHeight, overlayWidth, overlayHeight, relation.name, scaleX, scaleY)
}

internal fun diagnoseCaptureGeometry(
    frameWidth: Int, frameHeight: Int, overlayWidth: Int, overlayHeight: Int,
): CaptureGeometryDiagnostic {
    val hasArea = minOf(frameWidth, frameHeight, overlayWidth, overlayHeight) > 0
    val x = if (hasArea) overlayWidth.toFloat() / frameWidth else 0f
    val y = if (hasArea) overlayHeight.toFloat() / frameHeight else 0f
    val orientation = frameWidth.compareTo(frameHeight) * overlayWidth.compareTo(overlayHeight)
    val relation = when {
        !hasArea -> CaptureCoordinateRelation.INVALID
        frameWidth == overlayWidth && frameHeight == overlayHeight -> CaptureCoordinateRelation.MATCH
        orientation < 0 -> CaptureCoordinateRelation.ORIENTATION_MISMATCH
        abs(x - y) <= 0.01f -> CaptureCoordinateRelation.SCALED_SAME_ASPECT
        else -> CaptureCoordinateRelation.ASPECT_RATIO_MISMATCH
    }
    return CaptureGeometryDiagnostic(relation, frameWidth, frameHeight, overlayWidth, overlayHeight, x, y)
}

internal fun shouldResizeProjection(currentWidth: Int, currentHeight: Int, targetWidth: Int, targetHeight: Int) =
    minOf(targetWidth, targetHeight) > 0 && (currentWidth != targetWidth || currentHeight != targetHeight)
