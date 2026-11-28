package dev.clickn.translate.service

internal enum class CaptureQuickSettingsAction { STOP_SERVICE, REQUEST_START }

internal fun resolveCaptureQuickSettingsAction(serviceRunning: Boolean): CaptureQuickSettingsAction =
    if (serviceRunning) CaptureQuickSettingsAction.STOP_SERVICE else CaptureQuickSettingsAction.REQUEST_START
