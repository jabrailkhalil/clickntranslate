package dev.clickn.translate.rom

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.provider.Settings
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AndroidSettingsRoutesDeviceTest {
    private val target: Context get() = InstrumentationRegistry.getInstrumentation().targetContext

    @Test fun startupRoutesAlwaysEndAtThisAppsSettingsAndNeverAskForBatteryPermission() {
        for (brand in RomHelper.Brand.entries) {
            val routes = RomHelper.startupRoutes(target, brand)
            val fallback = routes.last()
            assertEquals(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, fallback.action)
            assertEquals(target.packageName, fallback.data?.schemeSpecificPart)
            assertTrue(routes.dropLast(1).all { it.component != null })
            assertEquals(brand == RomHelper.Brand.OTHER, routes.size == 1)
        }
        val xiaomi = RomHelper.startupRoutes(target, RomHelper.Brand.XIAOMI)
        assertEquals(target.packageName, xiaomi[1].getStringExtra("extra_pkgname"))
        assertEquals(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, RomHelper.batteryWhitelistIntents(target).first().action)
    }

    @Test fun unavailableRouteFallsBackOnceWithoutEditingTheCallersIntents() {
        val first = Intent("not.installed")
        val fallback = Intent("qa.settings.stub")
        val opened = mutableListOf<String>()
        val stub = object : ContextWrapper(target) {
            override fun startActivity(intent: Intent) {
                opened += requireNotNull(intent.action)
                assertTrue(intent.flags and Intent.FLAG_ACTIVITY_NEW_TASK != 0)
                if (intent.action == first.action) throw ActivityNotFoundException()
            }
        }
        assertTrue(RomHelper.launchFirstAvailable(stub, listOf(first, fallback, Intent("unused"))))
        assertEquals(listOf(first.action, fallback.action), opened)
        assertEquals(0, first.flags)
        assertEquals(0, fallback.flags)
        assertFalse(RomHelper.launchFirstAvailable(stub, emptyList()))
    }
}
