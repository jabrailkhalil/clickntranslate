package dev.clickn.translate.capture

import kotlinx.serialization.Serializable

private const val MIN_CROP_SIZE = 9

@Serializable
data class CaptureRegion(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = right - left
    val height get() = bottom - top

    fun isValid(): Boolean = minOf(width, height) >= MIN_CROP_SIZE

}

internal data class CaptureRegionOrigin(val x: Int, val y: Int)

private val fullScreenOrigin = CaptureRegionOrigin(0, 0)

internal fun captureRegionOrigin(region: CaptureRegion?): CaptureRegionOrigin = when {
    region == null || !region.isValid() -> fullScreenOrigin
    else -> CaptureRegionOrigin(region.left, region.top)
}
