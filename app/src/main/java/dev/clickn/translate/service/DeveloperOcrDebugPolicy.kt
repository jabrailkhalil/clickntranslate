package dev.clickn.translate.service

internal object DeveloperOcrDebugPolicy {
    fun redBoxActive(developerOptionsEnabled: Boolean, ocrRedBoxModeEnabled: Boolean) =
        developerOptionsEnabled && ocrRedBoxModeEnabled

    fun shouldTranslate(developerOptionsEnabled: Boolean, ocrRedBoxModeEnabled: Boolean, showTranslation: Boolean) =
        showTranslation || !redBoxActive(developerOptionsEnabled, ocrRedBoxModeEnabled)
}
