package dev.clickn.translate.network

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.PowerManager
import android.os.SystemClock
import androidx.core.content.ContextCompat
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import javax.inject.Inject
import javax.inject.Singleton
import okhttp3.ConnectionPool
import timber.log.Timber

internal const val NETWORK_PERF_TAG = "NetworkPerf"

/** A wake before the first network request has no connections to evict. */
@Singleton
class ScreenWakeConnections @Inject constructor() {
    @Volatile private var current: ConnectionPool? = null

    internal fun attach(pool: ConnectionPool) {
        current = pool
    }

    internal fun evictIdle(): Int {
        val pool = current ?: return 0
        val idle = pool.idleConnectionCount()
        pool.evictAll()
        return idle
    }
}

@Singleton
class ScreenWakeNetworkRecovery @Inject constructor(
    @ApplicationContext private val context: Context,
    private val connections: ScreenWakeConnections,
    private val performanceDiagnostics: RuntimePerformanceDiagnostics,
) {
    private var active: ScreenWakeRecoveryState? = null
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            val event = when (intent?.action) {
                Intent.ACTION_SCREEN_ON -> ScreenPowerEvent.SCREEN_ON
                Intent.ACTION_SCREEN_OFF -> ScreenPowerEvent.SCREEN_OFF
                Intent.ACTION_USER_PRESENT -> ScreenPowerEvent.USER_PRESENT
                else -> return
            }
            observe(event)
        }
    }

    @Synchronized fun start() {
        if (active != null) return
        val power = context.getSystemService(PowerManager::class.java)
        val initial = ScreenWakeRecoveryPolicy.initialState(power?.isInteractive != false, SystemClock.elapsedRealtime())
        val broadcasts = IntentFilter(Intent.ACTION_SCREEN_ON).apply {
            addAction(Intent.ACTION_USER_PRESENT)
            addAction(Intent.ACTION_SCREEN_OFF)
        }
        ContextCompat.registerReceiver(context, receiver, broadcasts, ContextCompat.RECEIVER_NOT_EXPORTED)
        active = initial
        if (initial.recoveryPending) performanceDiagnostics.onScreenOff()
    }

    @Synchronized fun stop() {
        if (active == null) return
        active = null
        try {
            context.unregisterReceiver(receiver)
        } catch (e: RuntimeException) {
            Timber.w(e, "Failed to unregister screen wake network recovery")
        } finally {
            performanceDiagnostics.resetWakeContext()
        }
    }

    @Synchronized private fun observe(event: ScreenPowerEvent) {
        val previous = active ?: return
        if (event == ScreenPowerEvent.SCREEN_OFF) performanceDiagnostics.onScreenOff()
        val change = ScreenWakeRecoveryPolicy.transition(previous, event, SystemClock.elapsedRealtime())
        active = change.state
        if (!change.evictIdleConnections) return
        val idle = connections.evictIdle()
        performanceDiagnostics.onScreenWake(change.screenOffDurationMs, idle)
        val duration = change.screenOffDurationMs?.let { " screenOffMs=$it" }.orEmpty()
        val message = "[network-wake] cleared idle cloud connections=$idle$duration"
        Timber.tag(NETWORK_PERF_TAG).i(message)
    }
}
