package dev.clickn.translate.appcontext

import android.content.Intent
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.ForegroundAppDetectionMode
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ApplicationScopeDeviceTest {
    @Test fun homeAndSystemEventsPreserveTheLastEligibleApplication() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val resolver = ForegroundAppResolver(context)
        assertNull(resolver.resolve(ForegroundAppDetectionMode.DISABLED))
        val source = "dev.clickn.qa.reader"
        resolver.recordAccessibilityPackage(source)
        resolver.recordAccessibilityPackage(context.packageName)
        resolver.recordAccessibilityPackage("com.android.systemui")
        val home = context.packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)
        home?.activityInfo?.packageName?.let(resolver::recordAccessibilityPackage)
        val result = resolver.resolve(ForegroundAppDetectionMode.ACCESSIBILITY)
        assertEquals(source, result?.packageName)
        assertEquals(source, result?.displayName)
        assertEquals(ForegroundAppSource.ACCESSIBILITY, result?.source)
    }

    @Test fun launcherCatalogContainsDistinctExternalApplicationsAndUsableIcons() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val catalog = InstalledAppCatalog(context).launchableApps()
        assertFalse(catalog.isEmpty())
        assertFalse(catalog.any { it.packageName == context.packageName || it.displayName.isBlank() })
        assertEquals(catalog.size, catalog.distinctBy { it.packageName }.size)
        val px = selectableAppIconSizePx(context.resources.displayMetrics.density)
        catalog.mapNotNull { it.icon }.forEach { assertEquals(px, it.width); assertEquals(px, it.height) }
    }
}
