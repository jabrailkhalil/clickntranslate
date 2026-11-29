// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.service

import android.annotation.SuppressLint
import android.app.PendingIntent
import android.app.StatusBarManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import android.provider.Settings
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.Toast
import dagger.hilt.android.AndroidEntryPoint
import dev.clickn.translate.R
import dev.clickn.translate.capture.CaptureStartRequestActivity
import dev.clickn.translate.data.AppLocalePrefs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach

/** The unlock UI outlives the click, and system callbacks from older clicks can arrive late. */
internal class PendingTileStart {
    private var latest: Any? = null

    fun clear() { latest = null }

    fun next(running: () -> Boolean, launch: () -> Unit): Runnable {
        val ticket = Any()
        latest = ticket
        return Runnable {
            if (latest === ticket) {
                clear()
                if (!running()) launch()
            }
        }
    }
}

@AndroidEntryPoint
class CaptureQuickSettingsTileService : TileService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val pending = PendingTileStart()
    private var updates: Job? = null

    override fun onStartListening() {
        super.onStartListening()
        if (updates == null) {
            updates = CaptureServiceState.running.onEach(::updateTileState).launchIn(scope)
        }
    }

    override fun onStopListening() {
        updates?.cancel()
        updates = null
        super.onStopListening()
    }

    override fun onDestroy() {
        pending.clear()
        scope.cancel()
        super.onDestroy()
    }

    override fun onClick() {
        super.onClick()
        try {
            when (resolveCaptureQuickSettingsAction(CaptureServiceState.running.value)) {
                CaptureQuickSettingsAction.STOP_SERVICE -> {
                    pending.clear()
                    startService(CaptureService.stopIntent(this))
                }
                CaptureQuickSettingsAction.REQUEST_START -> {
                    val startAction = pending.next({ CaptureServiceState.running.value }, ::openConsent)
                    if (isLocked) unlockAndRun(startAction) else startAction.run()
                }
            }
        } catch (_: RuntimeException) {
            pending.clear()
            failedToOpen()
        }
    }

    @SuppressLint("StartActivityAndCollapseDeprecated")
    private fun openConsent() {
        val intent = CaptureStartRequestActivity.newIntent(this)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                val pendingIntent = PendingIntent.getActivity(this, 0x5142, intent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                startActivityAndCollapse(pendingIntent)
            } else {
                @Suppress("DEPRECATION")
                startActivityAndCollapse(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
        } catch (_: RuntimeException) {
            failedToOpen()
        }
    }

    private fun updateTileState(running: Boolean) {
        val tile = qsTile ?: return
        val strings = AppLocalePrefs.live(this)
        val action = strings.getString(if (running) R.string.integration_tile_stop else R.string.integration_tile_start)
        tile.label = strings.getString(R.string.quick_settings_tile_label)
        tile.state = if (running) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        tile.contentDescription = "${tile.label}. $action"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) tile.subtitle = action
        tile.updateTile()
    }

    private fun failedToOpen() {
        showFailure(this)
        updateTileState(CaptureServiceState.running.value)
    }

    companion object {
        fun requestAdd(context: Context) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                val manager = context.getSystemService(StatusBarManager::class.java)
                if (manager != null) try {
                    manager.requestAddTileService(ComponentName(context, CaptureQuickSettingsTileService::class.java),
                        AppLocalePrefs.live(context).getString(R.string.quick_settings_tile_label),
                        Icon.createWithResource(context, R.drawable.ic_menu_full_screen), context.mainExecutor) { }
                    return
                } catch (_: RuntimeException) {
                    // Some system UIs expose the service but have no tile-add prompt.
                }
            }
            for (action in listOf("android.settings.QUICK_SETTINGS_SETTINGS", Settings.ACTION_SETTINGS)) {
                try {
                    context.startActivity(Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    return
                } catch (_: RuntimeException) {
                    // The device can lack either Settings activity.
                }
            }
            showFailure(context)
        }

        private fun showFailure(context: Context) {
            Toast.makeText(AppLocalePrefs.live(context), R.string.integration_tile_launch_failed, Toast.LENGTH_LONG).show()
        }
    }
}
