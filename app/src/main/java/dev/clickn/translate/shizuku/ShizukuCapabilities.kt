package dev.clickn.translate.shizuku

import android.content.Context
import android.content.pm.PackageManager
import dev.clickn.translate.shizuku.ShizukuCapabilities.Availability
import javax.inject.Inject
import javax.inject.Singleton

internal data class ShizukuAvailabilitySnapshot(
    val knownBackendInstalled: Boolean, val shizukuPlusCompatibilityRequired: Boolean,
    val serviceRunning: Boolean, val permissionGranted: Boolean, val shellPrivilegeOk: Boolean,
)

internal enum class ShizukuBackendPackage(val packageName: String) {
    SHIZUKU("moe.shizuku.privileged.api"), LEGACY_SHIZUKU("moe.shizuku.api"),
    NIGHTZUKU("kerneldroid.nightzuku"), SHIZUKU_PLUS("af.shizuku.plus.api"),
}

internal data class InstalledShizukuBackends(val packages: Set<ShizukuBackendPackage>) {
    val anyKnownBackendInstalled get() = packages.isNotEmpty()
    val shizukuPlusCompatibilityRequired get() = packages.singleOrNull() == ShizukuBackendPackage.SHIZUKU_PLUS
}

internal fun resolveInstalledShizukuBackends(installedPackageNames: Set<String>) =
    InstalledShizukuBackends(ShizukuBackendPackage.entries.filterTo(linkedSetOf()) { it.packageName in installedPackageNames })

internal fun resolveShizukuAvailability(snapshot: ShizukuAvailabilitySnapshot): Availability = with(snapshot) {
    if (serviceRunning) {
        when {
            !permissionGranted -> Availability.INSTALLED_NOT_GRANTED
            shellPrivilegeOk -> Availability.READY
            else -> Availability.INSTALLED_NOT_PAIRED
        }
    } else {
        when {
            shizukuPlusCompatibilityRequired -> Availability.INSTALLED_COMPATIBILITY_REQUIRED
            knownBackendInstalled -> Availability.NOT_RUNNING
            else -> Availability.NOT_INSTALLED
        }
    }
}

internal fun shouldRefreshShizukuShellPrivilege(snapshot: ShizukuAvailabilitySnapshot) =
    resolveShizukuAvailability(snapshot) == Availability.INSTALLED_NOT_PAIRED

@Singleton
class ShizukuCapabilities @Inject constructor(private val manager: ShizukuManager) {
    enum class Availability { READY, INSTALLED_NOT_GRANTED, INSTALLED_NOT_PAIRED, INSTALLED_COMPATIBILITY_REQUIRED, NOT_INSTALLED, NOT_RUNNING }

    @Suppress("DEPRECATION")
    internal fun installedBackends(context: Context): InstalledShizukuBackends {
        val pm = context.packageManager
        val found = ShizukuBackendPackage.entries.filterTo(linkedSetOf()) { app ->
            try {
                pm.getPackageInfo(app.packageName, 0)
                true
            } catch (_: PackageManager.NameNotFoundException) {
                false
            } catch (_: RuntimeException) {
                false
            }
        }
        return InstalledShizukuBackends(found)
    }

    fun isShizukuInstalled(context: Context) = installedBackends(context).anyKnownBackendInstalled

    @Suppress("UNUSED_PARAMETER")
    fun isShizukuReady(context: Context) = manager.isServiceRunning() && manager.hasPermission() && manager.shellPrivilegeOk.value

    fun availability(context: Context): Availability {
        if (!manager.isServiceRunning()) {
            val installed = installedBackends(context)
            return resolveShizukuAvailability(ShizukuAvailabilitySnapshot(installed.anyKnownBackendInstalled,
                installed.shizukuPlusCompatibilityRequired, false, false, false))
        }
        val allowed = manager.hasPermission()
        val snapshot = ShizukuAvailabilitySnapshot(false, false, true, allowed, allowed && manager.shellPrivilegeOk.value)
        if (shouldRefreshShizukuShellPrivilege(snapshot)) manager.refreshShellPrivilege()
        return resolveShizukuAvailability(snapshot)
    }
}
