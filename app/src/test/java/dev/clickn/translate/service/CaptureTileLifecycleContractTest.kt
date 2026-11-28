package dev.clickn.translate.service

import org.junit.Assert.*
import org.junit.Test

class CaptureTileLifecycleContractTest {
    @Test fun tileOffersStartAgainWhenServiceStops() {
        val previous = CaptureServiceState.running.value
        try {
            for (started in listOf(false, true, true, false, false)) {
                CaptureServiceState.setRunning(started)
                assertEquals(started, CaptureServiceState.running.value)
                assertEquals(if (started) CaptureQuickSettingsAction.STOP_SERVICE else CaptureQuickSettingsAction.REQUEST_START,
                    resolveCaptureQuickSettingsAction(CaptureServiceState.running.value))
            }
        } finally { CaptureServiceState.setRunning(previous) }
    }
}
