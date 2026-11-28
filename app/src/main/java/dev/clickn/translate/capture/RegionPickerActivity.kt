package dev.clickn.translate.capture

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.core.view.WindowCompat
import androidx.lifecycle.lifecycleScope
import dagger.hilt.android.AndroidEntryPoint
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.util.physicalDisplaySize
import java.io.IOException
import javax.inject.Inject
import kotlinx.coroutines.launch
import timber.log.Timber

@AndroidEntryPoint
class RegionPickerActivity : ComponentActivity() {
    @Inject lateinit var settingsRepository: SettingsRepository
    private var picker: RegionPickerView? = null
    private var saving = false

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(AppLocalePrefs.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val attributes = window.attributes
            attributes.layoutInDisplayCutoutMode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
                WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            else WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            window.attributes = attributes
        }
        @Suppress("DEPRECATION")
        window.statusBarColor = Color.TRANSPARENT
        @Suppress("DEPRECATION")
        window.navigationBarColor = Color.TRANSPARENT
        lifecycleScope.launch {
            val size = physicalDisplaySize(this@RegionPickerActivity)
            val rect = if (savedInstanceState?.containsKey(SELECTION) == true) {
                restore(savedInstanceState, size.width, size.height)
            } else {
                try {
                    settingsRepository.rescaleCaptureRegionIfNeeded(size.width, size.height)?.takeIf(CaptureRegion::isValid)
                        ?.let { Rect(it.left, it.top, it.right, it.bottom) }
                } catch (failure: IOException) {
                    Timber.w(failure, "Could not read the previous screen selection")
                    null
                }
            }
            if (isFinishing || isDestroyed) return@launch
            val view = RegionPickerView(this@RegionPickerActivity, rect, ::finish, { persist(null) })
            picker = view
            setContentView(RegionPickerPanel(this@RegionPickerActivity, view, ::finish, ::persist))
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        picker?.let { view ->
            val rect = view.currentRect()
            val size = physicalDisplaySize(this)
            outState.putIntArray(SELECTION, rect?.let { intArrayOf(it.left, it.top, it.right, it.bottom, size.width, size.height) }
                ?: intArrayOf())
        }
    }

    private fun restore(state: Bundle, width: Int, height: Int): Rect? {
        val edges = state.getIntArray(SELECTION) ?: return null
        if (edges.size != 6 || edges[4] <= 0 || edges[5] <= 0) return null
        fun scale(value: Int, extent: Int, before: Int) = (value.toLong() * extent / before).coerceIn(0L, extent.toLong()).toInt()
        return Rect(scale(edges[0], width, edges[4]), scale(edges[1], height, edges[5]),
            scale(edges[2], width, edges[4]), scale(edges[3], height, edges[5])).takeIf { !it.isEmpty }
    }

    private fun persist(rect: Rect?) {
        if (saving) return
        saving = true
        lifecycleScope.launch {
            try {
                val size = physicalDisplaySize(this@RegionPickerActivity)
                val region = rect?.let { CaptureRegion(it.left, it.top, it.right, it.bottom) }
                settingsRepository.setCaptureRegion(region, size.width, size.height)
                finish()
            } catch (failure: IOException) {
                Timber.w(failure, "Could not save the screen selection")
                android.widget.Toast.makeText(this@RegionPickerActivity, dev.clickn.translate.R.string.region_picker_save_failed,
                    android.widget.Toast.LENGTH_LONG).show()
            } finally {
                saving = false
            }
        }
    }

    companion object {
        private const val SELECTION = "capture_region_in_progress"
        fun newIntent(context: Context): Intent =
            Intent(context, RegionPickerActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
}
