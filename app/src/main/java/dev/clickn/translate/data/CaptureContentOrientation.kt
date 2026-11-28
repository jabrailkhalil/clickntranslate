package dev.clickn.translate.data

import kotlinx.serialization.Serializable

/** Stored by name in settings and presets, including backups from earlier versions. */
@Serializable
enum class CaptureContentOrientation {
    AUTO, LANDSCAPE, PORTRAIT;

    fun needsRotationEstimate(width: Int, height: Int): Boolean {
        if (width <= 0 || height <= 0) return false
        return when (this) {
            LANDSCAPE -> width < height
            PORTRAIT -> width >= height
            AUTO -> false
        }
    }
}
