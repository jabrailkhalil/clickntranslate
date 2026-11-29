package dev.clickn.translate.service

import dev.clickn.translate.capture.CaptureBackend
import org.junit.Assert.*
import org.junit.Test

class CaptureBackendStartupTest {
    @Test fun explicitChoiceWinsOverLegacyShortcutForEveryBackend() {
        for (backend in CaptureBackend.entries) for (oldShortcut in listOf(true, false)) {
            assertEquals(backend, serviceCaptureBackend(backend.name, oldShortcut))
        }
    }

    @Test fun refuseUnknownValuesEvenWhenTheShortcutCarriesAValidOlderMode() {
        for (unsupported in listOf("", "SYSTEM", "shizuku", " MediaProjection")) for (legacy in listOf(true, false)) {
            assertThrows(IllegalStateException::class.java) { serviceCaptureBackend(unsupported, legacy) }
        }
    }

    @Test fun withoutAnExplicitChoiceLegacySystemAndShellDefaultsStillWork() {
        assertEquals(CaptureBackend.MEDIA_PROJECTION, serviceCaptureBackend(null, false))
        assertEquals(CaptureBackend.SHIZUKU, serviceCaptureBackend(null, true))
    }
}
