package dev.clickn.translate.rom

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import java.util.Locale
import timber.log.Timber

object RomHelper {
    enum class Brand(vararg names: String) {
        XIAOMI("xiaomi", "redmi"), OPPO("oppo", "realme"), VIVO("vivo", "iqoo"),
        HUAWEI("huawei", "honor"), SAMSUNG("samsung"), MEIZU("meizu"), ONEPLUS("oneplus"), OTHER;

        internal val aliases = names.toList()
    }

    val brand: Brand by lazy { identify(Build.MANUFACTURER, Build.BRAND) }

    internal fun identify(manufacturer: String, brandName: String): Brand {
        for (field in listOf(manufacturer, brandName)) {
            val name = field.lowercase(Locale.ROOT)
            Brand.entries.firstOrNull { brand -> brand.aliases.any(name::contains) }?.let { return it }
        }
        return Brand.OTHER
    }

    private fun packageUri(context: Context) = Uri.fromParts("package", context.packageName, null)
    private fun details(context: Context) = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, packageUri(context))

    fun autoStartIntents(context: Context): List<Intent> = startupRoutes(context, brand)

    internal fun startupRoutes(context: Context, device: Brand): List<Intent> = buildList {
        fun offer(owner: String, activity: String, withPackage: Boolean = false) {
            val intent = Intent().setComponent(ComponentName(owner, activity))
            if (withPackage) intent.putExtra("extra_pkgname", context.packageName)
            add(intent)
        }
        when (device) {
            Brand.XIAOMI -> {
                offer("com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity")
                offer("com.miui.securitycenter", "com.miui.permcenter.permissions.PermissionsEditorActivity", withPackage = true)
            }
            Brand.OPPO -> {
                offer("com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity")
                offer("com.coloros.safecenter", "com.coloros.safecenter.startupapp.StartupAppListActivity")
                offer("com.oppo.safe", "com.oppo.safe.permission.startup.StartupAppListActivity")
            }
            Brand.VIVO -> {
                offer("com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity")
                offer("com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity")
            }
            Brand.HUAWEI -> {
                offer("com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity")
                offer("com.huawei.systemmanager", "com.huawei.systemmanager.optimize.process.ProtectActivity")
            }
            Brand.SAMSUNG -> offer("com.samsung.android.lool", "com.samsung.android.sm.ui.battery.BatteryActivity")
            Brand.MEIZU -> offer("com.meizu.safe", "com.meizu.safe.permission.SmartBGActivity")
            Brand.ONEPLUS -> offer("com.oneplus.security", "com.oneplus.security.chainlaunch.view.ChainLaunchAppListActivity")
            Brand.OTHER -> Unit
        }
        add(details(context))
    }

    fun batteryWhitelistIntents(context: Context): List<Intent> = buildList {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            add(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, packageUri(context)))
            add(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
        add(details(context))
    }

    fun launchFirstAvailable(context: Context, intents: List<Intent>): Boolean = intents.any { candidate ->
        try {
            context.startActivity(Intent(candidate).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            true
        } catch (failure: RuntimeException) {
            Timber.d(failure, "Cannot open Android settings route %s", candidate.component ?: candidate.action)
            false
        }
    }

    fun isIgnoringBatteryOptimizations(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return true
        return context.getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(context.packageName) == true
    }
}
