// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.capture

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.AndroidEntryPoint
import dagger.hilt.android.lifecycle.HiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.ui.MainActivity
import dev.clickn.translate.ui.OverlayPermissionGuideActivity
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import timber.log.Timber

@AndroidEntryPoint
class CaptureStartRequestActivity : ComponentActivity() {
    private val viewModel: CaptureStartViewModel by viewModels()

    // Keep registration order stable across upgrades while the system holds a result.
    private val projection = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val token = result.data
        if (result.resultCode == Activity.RESULT_OK && token != null) {
            viewModel.projectionGranted(result.resultCode, token)
        } else viewModel.projectionDenied()
    }
    private val overlay = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        viewModel.overlayPermissionReturned(result.resultCode == Activity.RESULT_OK && Settings.canDrawOverlays(this))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                viewModel.stage.collectLatest(::present)
            }
        }
    }

    private suspend fun present(stage: CaptureStartStage) {
        when (stage) {
            CaptureStartStage.WAITING -> Unit
            CaptureStartStage.PROJECTION -> if (viewModel.canPrepareProjection()) {
                launchPermission {
                    val fullDisplay = viewModel.shouldShareEntireScreen()
                    currentCoroutineContext().ensureActive()
                    val manager = getSystemService(MediaProjectionManager::class.java)
                    val picker = if (Build.VERSION.SDK_INT >= 34 && fullDisplay) {
                        manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
                    } else manager.createScreenCaptureIntent()
                    if (viewModel.consumeProjectionRequest()) projection.launch(picker)
                }
            }
            CaptureStartStage.OVERLAY_PERMISSION -> if (viewModel.consumeOverlayRequest()) {
                launchPermission {
                    val guide = Intent(this, OverlayPermissionGuideActivity::class.java)
                        .putExtra(OverlayPermissionGuideActivity.FOR_CAPTURE, true)
                    overlay.launch(guide)
                }
            }
            CaptureStartStage.SETUP -> {
                val home = Intent(this, MainActivity::class.java).addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                // Mark delivery only after Android accepted it. A recreated permission host
                // can recover a pending setup transition without reopening a delivered one.
                startActivity(home)
                viewModel.setupOpened()
                finishRequest()
            }
            CaptureStartStage.FINISHED -> {
                if (viewModel.consumeOverlayDeniedNotice()) notify(R.string.capture_start_overlay_denied)
                finishRequest()
            }
        }
    }

    private suspend inline fun launchPermission(action: () -> Unit) {
        try {
            action()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Could not open capture permission screen")
            notify(R.string.capture_start_permission_unavailable)
            viewModel.permissionLaunchFailed()
        }
    }

    private fun notify(message: Int) {
        Toast.makeText(AppLocalePrefs.live(this), message, Toast.LENGTH_LONG).show()
    }

    private fun finishRequest() {
        if (!isFinishing) finish()
    }

    companion object {
        fun newIntent(context: Context): Intent = Intent(context, CaptureStartRequestActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION)
    }
}

enum class CaptureStartStage { WAITING, PROJECTION, OVERLAY_PERMISSION, SETUP, FINISHED }

internal fun restoredCaptureStage(pending: CapturePendingPermission, setupPending: Boolean): CaptureStartStage =
    when (pending) {
        CapturePendingPermission.NONE -> CaptureStartStage.WAITING
        CapturePendingPermission.OVERLAY -> CaptureStartStage.OVERLAY_PERMISSION
        CapturePendingPermission.PROJECTION -> CaptureStartStage.PROJECTION
        CapturePendingPermission.FINISHED -> if (setupPending) CaptureStartStage.SETUP else CaptureStartStage.FINISHED
    }

@HiltViewModel
class CaptureStartViewModel @Inject constructor(
    private val coordinator: CaptureStartCoordinator,
    private val savedState: SavedStateHandle,
    private val settingsRepository: SettingsRepository,
) : ViewModel() {
    private val admission = CapturePermissionAdmission(restore())
    private val ownsGate = coordinator.gate.acquire(admission)
    private val currentStage = MutableStateFlow(restoredCaptureStage(admission.snapshot.pending,
        savedState.get<Boolean>("captureSetupPending") == true))
    val stage = currentStage.asStateFlow()

    init {
        when {
            !ownsGate -> complete()
            currentStage.value == CaptureStartStage.WAITING -> prepare()
        }
    }

    private fun restore(): CapturePermissionSnapshot {
        val stored = savedState.get<String>("capturePendingPermission")
        val permission = when {
            stored != null -> CapturePendingPermission.entries.find { it.name == stored } ?: CapturePendingPermission.FINISHED
            savedState.get<Boolean>("projectionRequested") == true -> CapturePendingPermission.PROJECTION
            else -> CapturePendingPermission.NONE
        }
        return CapturePermissionSnapshot(permission, savedState.get<Boolean>("captureOverlayAttempted") == true,
            savedState.get<Boolean>("captureOverlayDeniedNotice") == true)
    }

    private fun publish(next: CaptureStartStage) {
        val snapshot = admission.snapshot
        savedState["capturePendingPermission"] = snapshot.pending.name
        savedState["projectionRequested"] = snapshot.pending == CapturePendingPermission.PROJECTION
        savedState["captureOverlayAttempted"] = snapshot.overlayAttempted
        savedState["captureOverlayDeniedNotice"] = snapshot.overlayDeniedNotice
        savedState["captureSetupPending"] = next == CaptureStartStage.SETUP
        currentStage.value = next
    }

    private fun prepare() {
        viewModelScope.launch {
            if (!available(CaptureStartStage.WAITING)) return@launch
            try {
                val next = coordinator.prepare()
                currentCoroutineContext().ensureActive()
                if (!available(CaptureStartStage.WAITING)) return@launch
                when (next) {
                    CaptureStartDecision.AlreadyRunning -> complete()
                    CaptureStartDecision.OpenSetup -> complete(CaptureStartStage.SETUP)
                    CaptureStartDecision.OpenOverlaySettings -> if (admission.snapshot.overlayAttempted) {
                        admission.finishOverlayDenied()
                        complete()
                    } else publish(CaptureStartStage.OVERLAY_PERMISSION)
                    is CaptureStartDecision.Ready -> if (next.backend == CaptureBackend.MEDIA_PROJECTION) {
                        publish(CaptureStartStage.PROJECTION)
                    } else {
                        coordinator.start(next.backend)
                        complete(holdUntilHostCloses = true)
                    }
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                Timber.w(failure, "Could not prepare screen capture")
                complete(CaptureStartStage.SETUP)
            }
        }
    }

    private fun available(expected: CaptureStartStage): Boolean = ownsGate && currentStage.value == expected &&
        admission.snapshot.pending == CapturePendingPermission.NONE

    fun canPrepareProjection(): Boolean = available(CaptureStartStage.PROJECTION)

    fun consumeProjectionRequest(): Boolean = canPrepareProjection() && admission.beginProjection().also {
        if (it) publish(CaptureStartStage.PROJECTION)
    }

    fun consumeOverlayRequest(): Boolean = available(CaptureStartStage.OVERLAY_PERMISSION) && admission.beginOverlay().also {
        if (it) publish(CaptureStartStage.OVERLAY_PERMISSION)
    }

    fun overlayPermissionReturned(granted: Boolean) {
        if (!ownsGate || !admission.consumeOverlayResult(granted)) return
        if (granted) {
            publish(CaptureStartStage.WAITING)
            prepare()
        } else complete()
    }

    fun consumeOverlayDeniedNotice(): Boolean = admission.consumeDeniedNotice().also {
        if (it) publish(currentStage.value)
    }

    fun setupOpened() = complete()

    fun permissionLaunchFailed() = complete()

    fun projectionDenied() {
        if (ownsGate && admission.consumeProjectionResult()) complete()
    }

    suspend fun shouldShareEntireScreen(): Boolean = settingsRepository.get().let { options ->
        shouldRequestEntireScreen(Build.VERSION.SDK_INT, options.developerOptionsEnabled, options.shareEntireScreen)
    }

    fun projectionGranted(code: Int, data: Intent) {
        if (!ownsGate || !admission.consumeProjectionResult()) return
        try {
            coordinator.start(CaptureBackend.MEDIA_PROJECTION, code, data)
            complete(holdUntilHostCloses = true)
        } catch (failure: Exception) {
            Timber.w(failure, "Could not start capture with granted projection")
            complete(CaptureStartStage.SETUP)
        }
    }

    private fun complete(next: CaptureStartStage = CaptureStartStage.FINISHED, holdUntilHostCloses: Boolean = false) {
        admission.finish()
        publish(next)
        if (!holdUntilHostCloses) coordinator.gate.release(admission)
    }

    override fun onCleared() {
        admission.finish()
        coordinator.gate.release(admission)
    }
}

internal enum class CapturePendingPermission { NONE, OVERLAY, PROJECTION, FINISHED }

internal data class CapturePermissionSnapshot(
    val pending: CapturePendingPermission = CapturePendingPermission.NONE,
    val overlayAttempted: Boolean = false,
    val overlayDeniedNotice: Boolean = false,
)

/** Single-use external admission; snapshot contains no Intent, projection token or settings. */
internal class CapturePermissionAdmission(initial: CapturePermissionSnapshot = CapturePermissionSnapshot()) {
    var snapshot = initial
        private set

    fun beginOverlay(): Boolean {
        if (snapshot.pending != CapturePendingPermission.NONE || snapshot.overlayAttempted) return false
        snapshot = snapshot.copy(pending = CapturePendingPermission.OVERLAY, overlayAttempted = true)
        return true
    }

    fun consumeOverlayResult(granted: Boolean): Boolean {
        if (snapshot.pending != CapturePendingPermission.OVERLAY) return false
        snapshot = snapshot.copy(pending = if (granted) CapturePendingPermission.NONE else CapturePendingPermission.FINISHED,
            overlayDeniedNotice = !granted)
        return true
    }

    fun beginProjection(): Boolean {
        if (snapshot.pending != CapturePendingPermission.NONE) return false
        snapshot = snapshot.copy(pending = CapturePendingPermission.PROJECTION)
        return true
    }

    fun consumeProjectionResult(): Boolean {
        if (snapshot.pending != CapturePendingPermission.PROJECTION) return false
        finish()
        return true
    }

    fun finishOverlayDenied() {
        snapshot = snapshot.copy(pending = CapturePendingPermission.FINISHED, overlayDeniedNotice = true)
    }

    fun consumeDeniedNotice(): Boolean = snapshot.overlayDeniedNotice.also {
        snapshot = snapshot.copy(overlayDeniedNotice = false)
    }

    fun finish() { snapshot = snapshot.copy(pending = CapturePendingPermission.FINISHED) }
}
