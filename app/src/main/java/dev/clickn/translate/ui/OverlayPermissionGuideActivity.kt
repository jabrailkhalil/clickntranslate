package dev.clickn.translate.ui

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.ThemeModePrefs
import dev.clickn.translate.trigger.AccessibilityServiceStatus
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeAccentPrefs

/** A user-controlled round trip through Settings, shared by capture and permission setup. */
class OverlayPermissionGuideActivity : ComponentActivity() {
    private enum class Step { OVERLAY, STILL_OFF, APP_INFO, RETRY }

    private var step by mutableStateOf(Step.OVERLAY)
    private var visitingSettings by mutableStateOf(false)
    private var settingsUnavailable by mutableStateOf(false)
    private var granted by mutableStateOf(false)
    private val accessibility get() = intent.getBooleanExtra(FOR_ACCESSIBILITY, false)
    private fun hasGrant() = if (accessibility) AccessibilityServiceStatus.isEnabled(this) else Settings.canDrawOverlays(this)

    private val settings = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        visitingSettings = false
        granted = hasGrant()
        when {
            granted -> finishGranted()
            step == Step.APP_INFO -> step = Step.RETRY
            Build.VERSION.SDK_INT >= 33 -> step = Step.STILL_OFF
            else -> finish()
        }
    }

    override fun attachBaseContext(newBase: Context) = super.attachBaseContext(AppLocalePrefs.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        step = Step.entries.firstOrNull { it.name == savedInstanceState?.getString("step") } ?: Step.OVERLAY
        visitingSettings = savedInstanceState?.getBoolean("visiting") == true
        settingsUnavailable = savedInstanceState?.getBoolean("unavailable") == true
        granted = hasGrant()
        if (savedInstanceState == null && granted && intent.getBooleanExtra(FOR_CAPTURE, false)) {
            finishGranted()
            return
        }
        val name = applicationInfo.loadLabel(packageManager).toString()
        val theme = ThemeModePrefs.read(this)
        val accent = ThemeAccentPrefs.read(this)
        setContent {
            ClickTranslateTheme(themeMode = theme, accent = accent) {
                val done = granted && (step != Step.OVERLAY || settingsUnavailable)
                val manualInfo = settingsUnavailable && step == Step.APP_INFO
                val message = when {
                    done -> R.string.setup_enabled
                    manualInfo -> R.string.overlay_guide_manual_info
                    settingsUnavailable -> if (accessibility) R.string.access_guide_retry else R.string.overlay_guide_manual_overlay
                    step == Step.APP_INFO -> R.string.overlay_guide_info_body
                    step == Step.STILL_OFF -> if (accessibility) R.string.access_guide_still_off else R.string.overlay_guide_still_off
                    step == Step.RETRY -> if (accessibility) R.string.access_guide_retry else R.string.overlay_guide_retry
                    else -> if (accessibility) R.string.setup_accessibility_body else R.string.setup_overlay_body
                }
                AlertDialog(
                    onDismissRequest = { finish() },
                    title = { Text(stringResource(if (accessibility) R.string.setup_accessibility else R.string.setup_overlay)) },
                    text = {
                        Column(Modifier.verticalScroll(rememberScrollState())) {
                            Text(stringResource(message, name))
                            if (!granted && Build.VERSION.SDK_INT >= 33 && step != Step.APP_INFO) {
                                TextButton(enabled = !visitingSettings, onClick = {
                                    settingsUnavailable = false
                                    step = Step.APP_INFO
                                }) { Text(stringResource(R.string.overlay_guide_locked)) }
                            }
                        }
                    },
                    confirmButton = {
                        TextButton(enabled = !visitingSettings, onClick = {
                            when {
                                done -> finishGranted()
                                manualInfo -> {
                                    settingsUnavailable = false
                                    step = Step.RETRY
                                }
                                else -> openSettings()
                            }
                        }) {
                            Text(stringResource(when {
                                done || manualInfo -> R.string.setup_next
                                step == Step.APP_INFO -> R.string.overlay_guide_open_info
                                accessibility -> R.string.access_guide_open
                                else -> R.string.overlay_guide_open_overlay
                            }))
                        }
                    },
                    dismissButton = {
                        TextButton(onClick = { finish() }) { Text(stringResource(R.string.overlay_guide_later)) }
                    },
                )
            }
        }
        // The readiness checklist can also be used to manage an existing grant.
        if (savedInstanceState == null && granted) openSettings()
    }

    override fun onResume() {
        super.onResume()
        granted = hasGrant()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString("step", step.name)
        outState.putBoolean("visiting", visitingSettings)
        outState.putBoolean("unavailable", settingsUnavailable)
        super.onSaveInstanceState(outState)
    }

    private fun openSettings() {
        if (visitingSettings || isFinishing) return
        val app = Uri.fromParts("package", packageName, null)
        val details = step == Step.APP_INFO
        val primary = when {
            details -> Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, app)
            accessibility -> Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
            else -> Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, app)
        }
        val fallback = when {
            details -> Settings.ACTION_MANAGE_APPLICATIONS_SETTINGS
            accessibility -> Settings.ACTION_SETTINGS
            else -> Settings.ACTION_MANAGE_OVERLAY_PERMISSION
        }
        visitingSettings = true
        settingsUnavailable = false
        if (!launchSettings(primary) && !launchSettings(Intent(fallback))) {
            visitingSettings = false
            settingsUnavailable = true
        }
    }

    private fun launchSettings(intent: Intent): Boolean = try {
        settings.launch(intent)
        true
    } catch (_: ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    private fun finishGranted() {
        setResult(Activity.RESULT_OK)
        finish()
    }

    companion object {
        const val FOR_CAPTURE = "dev.clickn.translate.overlay.FOR_CAPTURE"
        private const val FOR_ACCESSIBILITY = "dev.clickn.translate.guide.ACCESSIBILITY"
        fun accessibilityIntent(context: Context) = Intent(context, OverlayPermissionGuideActivity::class.java)
            .putExtra(FOR_ACCESSIBILITY, true)
    }
}
