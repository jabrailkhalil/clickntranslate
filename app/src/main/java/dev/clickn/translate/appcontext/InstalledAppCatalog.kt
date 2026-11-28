package dev.clickn.translate.appcontext

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ResolveInfo
import android.graphics.Bitmap
import androidx.core.graphics.drawable.toBitmap
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.coroutineContext
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext

internal const val SELECTABLE_APP_ICON_SIZE_DP = 40
internal fun selectableAppIconSizePx(density: Float): Int = maxOf(1, (density * SELECTABLE_APP_ICON_SIZE_DP).roundToInt())

data class SelectableApp(val packageName: String, val displayName: String, val icon: Bitmap? = null)

internal object SelectableAppPolicy {
    private val separators = Regex("\\s+")
    private val byLabel = compareBy<SelectableApp>({ it.displayName.lowercase(Locale.ROOT) }, { it.packageName.lowercase(Locale.ROOT) })

    fun normalize(apps: List<SelectableApp>, ownPackageName: String): List<SelectableApp> {
        val selected = LinkedHashMap<String, SelectableApp>()
        for (item in apps) {
            val pkg = item.packageName.trim()
            if (pkg.isEmpty() || pkg == ownPackageName) continue
            val entry = item.copy(packageName = pkg, displayName = item.displayName.trim().ifEmpty { pkg })
            val previous = selected[pkg]
            if (previous == null || byLabel.compare(entry, previous) < 0) selected[pkg] = entry
        }
        return selected.values.sortedWith(byLabel)
    }

    fun filter(apps: List<SelectableApp>, query: String): List<SelectableApp> {
        val search = query.trim().lowercase(Locale.ROOT)
        if (search.isEmpty()) return apps
        val words = search.split(separators)
        return apps.filter { item ->
            val index = (item.displayName + "\n" + item.packageName).lowercase(Locale.ROOT)
            words.all { word -> word in index }
        }
    }
}

@Singleton
class InstalledAppCatalog @Inject constructor(@ApplicationContext private val context: Context) {
    @Suppress("DEPRECATION")
    suspend fun launchableApps(): List<SelectableApp> = withContext(Dispatchers.IO) {
        val manager = context.packageManager
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val activities = manager.queryIntentActivities(intent, PackageManager.MATCH_ALL)
        val rows = ArrayList<SelectableApp>(activities.size)
        val sources = HashMap<Pair<String,String>, ResolveInfo>()
        for (activity in activities) {
            coroutineContext.ensureActive()
            val pkg = activity.activityInfo?.packageName?.trim().orEmpty()
            if (pkg.isEmpty() || pkg == context.packageName) continue
            val title = runCatching { activity.loadLabel(manager)?.toString().orEmpty().trim() }.getOrDefault("").ifEmpty { pkg }
            if (sources.putIfAbsent(pkg to title, activity) == null) rows.add(SelectableApp(pkg, title))
        }
        val size = selectableAppIconSizePx(context.resources.displayMetrics.density)
        SelectableAppPolicy.normalize(rows, context.packageName).map { entry ->
            coroutineContext.ensureActive()
            val resolve = sources.getValue(entry.packageName to entry.displayName)
            val icon = runCatching { resolve.loadIcon(manager)?.toBitmap(size, size, Bitmap.Config.ARGB_8888) }.getOrNull()
            entry.copy(icon = icon)
        }
    }
}
