package dev.clickn.translate.capture

import android.graphics.Bitmap
import kotlinx.serialization.Serializable

private const val MIN_CROP_SIZE = 9

@Serializable
data class CaptureRegion(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = right - left
    val height get() = bottom - top

    fun isValid(): Boolean = right.toLong() - left >= MIN_CROP_SIZE && bottom.toLong() - top >= MIN_CROP_SIZE

    internal fun intersectFrame(frameWidth: Int, frameHeight: Int): CaptureRegion? {
        if (frameWidth < MIN_CROP_SIZE || frameHeight < MIN_CROP_SIZE) return null
        val clipped = CaptureRegion(left.coerceIn(0, frameWidth), top.coerceIn(0, frameHeight),
            right.coerceIn(0, frameWidth), bottom.coerceIn(0, frameHeight))
        return clipped.takeIf(CaptureRegion::isValid)
    }
}

/** An absent selection requests the screen. An explicit selection with no readable pixels requests nothing. */
internal fun selectedCaptureBitmap(source: Bitmap, region: CaptureRegion?): Bitmap? {
    if (region == null) return source
    val bounds = region.intersectFrame(source.width, source.height) ?: return null
    if (bounds.width == source.width && bounds.height == source.height) return source
    return Bitmap.createBitmap(source, bounds.left, bounds.top, bounds.width, bounds.height)
}

internal data class CaptureRegionOrigin(val x: Int, val y: Int)

private val fullScreenOrigin = CaptureRegionOrigin(0, 0)

internal fun captureRegionOrigin(region: CaptureRegion?): CaptureRegionOrigin = when {
    region == null || !region.isValid() -> fullScreenOrigin
    else -> CaptureRegionOrigin(region.left.coerceAtLeast(0), region.top.coerceAtLeast(0))
}
