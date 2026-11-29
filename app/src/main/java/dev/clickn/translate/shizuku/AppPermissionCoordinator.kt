// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.shizuku

import android.content.Context
import android.os.Process
import android.provider.Settings
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.trigger.AccessibilityServiceStatus
import dev.clickn.translate.trigger.ClickTranslateAccessibilityService
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

@Singleton
class AppPermissionCoordinator @Inject constructor(
    @ApplicationContext private val context: Context,
    private val shizuku: ShizukuManager,
) {
    private val admission = Mutex()

    /** Called from the user's Shizuku setup action, which may show its consent dialog. */
    suspend fun configure(): AppPermissionResult = prepare(shizuku::ensureReady)

    /** An accessibility shortcut must fall back to system Settings without prompting for Shizuku. */
    suspend fun configureIfReady(): AppPermissionResult {
        if (!ready()) return currentState().result()
        return prepare {
            shizuku.verifyShellPrivilegeAsync()
            ready()
        }
    }

    private fun ready() = shizuku.shellPrivilegeOk.value && shizuku.hasPermission() && shizuku.isServiceRunning()

    private suspend fun prepare(authorize: suspend () -> Boolean): AppPermissionResult = admission.withLock {
        val user = Process.myUid() / 100_000
        prepareMissingAppPermissions(
            readState = ::currentState,
            ensureShizukuReady = authorize,
            grantOverlay = { shizuku.grantOverlayPermission(context.packageName, user.toString()) },
            enableAccessibility = {
                updateServiceMembership(
                    read = { shizuku.executeSettingsCommand(accessibilitySettingsCommand(user)) },
                    includeOwn = { previous ->
                        withAccessibilityService(previous, context.packageName, ClickTranslateAccessibilityService::class.java.name)
                    },
                    write = { merged -> shizuku.executeSettingsCommand(accessibilitySettingsCommand(user, merged)) != null },
                )
            },
        )
    }

    internal fun currentState() = AppPermissionState(
        overlayGranted = Settings.canDrawOverlays(context),
        accessibilityEnabled = AccessibilityServiceStatus.isEnabled(context),
        accessibilityConnected = ClickTranslateAccessibilityService.isConnected(),
    )
}

/** Settings offers no compare-and-set. Re-read shared membership before writing a merged list. */
internal suspend fun updateServiceMembership(
    read: suspend () -> String?,
    includeOwn: (String) -> String,
    write: suspend (String) -> Boolean,
): Boolean {
    var observed = read()?.trim() ?: return false
    repeat(3) {
        val wanted = includeOwn(observed)
        if (wanted == observed) return true
        val live = read()?.trim() ?: return false
        if (live == observed) return write(wanted)
        observed = live
    }
    // The system screen or another app is still editing this list. Leave its latest choice intact.
    return includeOwn(observed) == observed
}
