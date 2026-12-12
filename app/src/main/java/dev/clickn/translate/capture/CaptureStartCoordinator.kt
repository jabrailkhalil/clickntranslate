package dev.clickn.translate.capture

import android.content.Context
import android.content.Intent
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.service.CaptureService
import dev.clickn.translate.service.CaptureServiceState
import dev.clickn.translate.shizuku.ShizukuCapabilities
import dev.clickn.translate.shizuku.ShizukuManager
import dev.clickn.translate.trigger.AccessibilityServiceStatus
import dev.clickn.translate.trigger.ClickTranslateAccessibilityService
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.delay
import timber.log.Timber

internal sealed interface CaptureStartDecision {
    data class Ready(val backend: CaptureBackend) : CaptureStartDecision
    data object AlreadyRunning : CaptureStartDecision
    data object OpenOverlaySettings : CaptureStartDecision
    data object OpenSetup : CaptureStartDecision
}

@Singleton
class CaptureStartCoordinator @Inject constructor(
    @ApplicationContext private val context: Context,
    private val shizuku: ShizukuManager,
    private val capabilities: ShizukuCapabilities,
    private val logs: LogRepository,
) {
    internal val gate = CaptureStartGate()

    internal suspend fun prepare(): CaptureStartDecision {
        if (CaptureServiceState.running.value) return CaptureStartDecision.AlreadyRunning
        CaptureStartPreference.initialize(context)
        val mode = CaptureStartPreference.mode.value
        if (mode != CaptureStartMode.SYSTEM) shizuku.verifyShellPrivilegeAsync()
        val useShizuku = mode != CaptureStartMode.SYSTEM &&
            resolveCaptureStartMode(mode, capabilities.availability(context)) == CaptureStartMode.SHIZUKU
        if (useShizuku && !shizuku.ensureReady()) return CaptureStartDecision.OpenSetup
        if (!Settings.canDrawOverlays(context)) return CaptureStartDecision.OpenOverlaySettings
        if (CaptureServiceState.running.value) return CaptureStartDecision.AlreadyRunning
        if (useShizuku) return CaptureStartDecision.Ready(CaptureBackend.SHIZUKU)
        val backend = chooseSystemBackend()
        return if (CaptureServiceState.running.value) CaptureStartDecision.AlreadyRunning
        else CaptureStartDecision.Ready(backend)
    }

    private suspend fun chooseSystemBackend(): CaptureBackend {
        val sdk = Build.VERSION.SDK_INT
        if (sdk >= Build.VERSION_CODES.R && AccessibilityServiceStatus.isEnabled(context)) {
            // Enabling the service and its screenshot callback are separate Android events.
            repeat(15) {
                if (ClickTranslateAccessibilityService.isScreenshotReady()) return CaptureBackend.ACCESSIBILITY
                delay(100L)
            }
        }
        return systemCaptureBackend(sdk, ClickTranslateAccessibilityService.isConnected(),
            ClickTranslateAccessibilityService.isScreenshotReady())
    }

    internal fun start(backend: CaptureBackend, resultCode: Int = 0, data: Intent? = null) {
        if (CaptureServiceState.running.value) return
        val request = Intent(context, CaptureService::class.java)
            .setAction(CaptureService.ACTION_START)
            .putExtra(CaptureService.EXTRA_CAPTURE_BACKEND, backend.name)
        if (backend == CaptureBackend.MEDIA_PROJECTION) {
            request.putExtra(CaptureService.EXTRA_RESULT_DATA, requireNotNull(data))
            request.putExtra(CaptureService.EXTRA_RESULT_CODE, resultCode)
        }
        Timber.i("Starting screen capture with %s", backend)
        // minSdk 26: the platform call, unlike ContextCompat, also reports a missing service.
        requireCaptureServiceStart({ context.startForegroundService(request) != null }) { failure ->
            logs.error(LogRepository.Category.CAPTURE, context.getString(R.string.log_msg_capture_failed), failure)
            Toast.makeText(context, R.string.toast_capture_failed, Toast.LENGTH_LONG).show()
        }
    }
}

/** The permission host only holds its start gate until close when Android accepted the request. */
internal inline fun requireCaptureServiceStart(start: () -> Boolean, reportFailure: (Exception) -> Unit) {
    try {
        check(start()) { "Android did not resolve the capture service" }
    } catch (failure: Exception) {
        reportFailure(failure)
        throw failure // Let the host release the gate and return to setup, not the success path.
    }
}
