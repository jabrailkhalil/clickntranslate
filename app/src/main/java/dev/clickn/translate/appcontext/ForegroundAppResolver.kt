package dev.clickn.translate.appcontext

import android.app.AppOpsManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.content.Intent
import android.os.Process
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.ForegroundAppDetectionMode
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

enum class ForegroundAppSource { ACCESSIBILITY, USAGE_ACCESS }

data class ForegroundApp(
    val packageName: String, val displayName: String, val observedAtMs: Long, val source: ForegroundAppSource,
)

private const val LOOKBACK = 86_400_000L

internal fun isUsageAccessModeGranted(mode: Int) = mode == AppOpsManager.MODE_ALLOWED

internal fun isUsageAccessGranted(mode: Int, hasReadableUsageEvents: Boolean) =
    hasReadableUsageEvents || isUsageAccessModeGranted(mode)

@Suppress("DEPRECATION")
internal fun isUsageAccessGranted(context: Context): Boolean {
    val ops = context.getSystemService(AppOpsManager::class.java)
    val mode = runCatching {
        ops?.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), context.packageName)
    }.getOrNull()
    if (mode == AppOpsManager.MODE_ALLOWED) return true
    val now = System.currentTimeMillis()
    return runCatching {
        context.getSystemService(UsageStatsManager::class.java)?.queryEvents(now - LOOKBACK, now)?.hasNextEvent() == true
    }.getOrDefault(false)
}

internal object ForegroundAppSelectionPolicy {
    fun select(mode: ForegroundAppDetectionMode, accessibility: ForegroundApp?, usageAccess: ForegroundApp?): ForegroundApp? =
        when (mode) {
            ForegroundAppDetectionMode.DISABLED -> null
            ForegroundAppDetectionMode.USAGE_ACCESS -> usageAccess
            ForegroundAppDetectionMode.ACCESSIBILITY -> accessibility
            ForegroundAppDetectionMode.AUTO -> when {
                accessibility == null -> usageAccess
                usageAccess != null && usageAccess.observedAtMs > accessibility.observedAtMs -> usageAccess
                else -> accessibility
            }
        }
}

@Singleton
class ForegroundAppResolver @Inject constructor(@ApplicationContext private val context: Context) {
    private data class Seen(val app: String, val timestamp: Long)
    private var newest: Seen? = null
    private var preceding: Seen? = null

    private fun usable(pkg: String): Boolean = pkg.isNotBlank() && pkg != context.packageName &&
        pkg != "com.android.systemui" && pkg != "com.android.permissioncontroller" && pkg != "com.google.android.permissioncontroller"

    // Framework callbacks run on the main thread. Only keep the last two distinct package names here;
    // looking up the current launcher and resolving display names can wait until a consumer asks.
    @Synchronized
    fun recordAccessibilityPackage(packageName: CharSequence?) {
        val pkg = packageName?.toString() ?: return
        if (!usable(pkg)) return
        if (pkg != newest?.app) preceding = newest
        newest = Seen(pkg, System.currentTimeMillis())
    }

    fun hasUsageAccess() = isUsageAccessGranted(context)

    suspend fun resolve(mode: ForegroundAppDetectionMode): ForegroundApp? {
        if (mode == ForegroundAppDetectionMode.DISABLED) return null
        return withContext(Dispatchers.IO) {
            val manager = context.packageManager
            val home = runCatching {
                manager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)?.activityInfo?.packageName
            }.getOrNull()
            val accessibility = if (mode == ForegroundAppDetectionMode.USAGE_ACCESS) null else synchronized(this@ForegroundAppResolver) {
                newest?.takeUnless { it.app == home } ?: preceding?.takeUnless { it.app == home }
            }
            val usage = if (mode == ForegroundAppDetectionMode.ACCESSIBILITY) null else latestResumed(home)
            fun evidence(item: Seen?, source: ForegroundAppSource) =
                item?.let { ForegroundApp(it.app, it.app, it.timestamp, source) }
            val match = ForegroundAppSelectionPolicy.select(mode, evidence(accessibility, ForegroundAppSource.ACCESSIBILITY),
                evidence(usage, ForegroundAppSource.USAGE_ACCESS)) ?: return@withContext null
            val label = runCatching { manager.getApplicationInfo(match.packageName, 0).loadLabel(manager).toString() }
                .getOrDefault(match.packageName)
            match.copy(displayName = label)
        }
    }

    @Suppress("DEPRECATION")
    private fun latestResumed(home: String?): Seen? {
        val now = System.currentTimeMillis()
        val events = runCatching {
            context.getSystemService(UsageStatsManager::class.java)?.queryEvents(now - LOOKBACK, now)
        }.getOrNull() ?: return null
        val event = UsageEvents.Event()
        var result: Seen? = null
        while (events.getNextEvent(event)) {
            val pkg = event.packageName ?: continue
            // ACTIVITY_RESUMED is the newer name for the same platform event value.
            if (event.eventType == UsageEvents.Event.MOVE_TO_FOREGROUND && pkg != home && usable(pkg))
                result = Seen(pkg, event.timeStamp)
        }
        return result
    }
}
