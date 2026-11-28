package dev.clickn.translate.ui

internal object OrientationModelVisibilityPolicy {
    const val userManagementVisible = false

    @Suppress("UNUSED_PARAMETER")
    fun shouldReportMissingForPreset(textOrientationAutoDetect: Boolean, modelReady: Boolean): Boolean {
        // OCR can select the text orientation without a user-managed model.
        return false
    }
}
