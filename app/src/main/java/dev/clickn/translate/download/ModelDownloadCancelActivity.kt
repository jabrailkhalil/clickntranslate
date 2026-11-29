package dev.clickn.translate.download

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.work.WorkInfo
import androidx.work.WorkManager
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.ThemeModePrefs
import dev.clickn.translate.ui.ModelDownloadCancelDialog
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import java.util.UUID
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

internal fun modelDownloadNotificationId(raw: String?): UUID? {
    // UUID.fromString accepts shortened sections on some Android versions.
    if (raw?.length != 36) return null
    val id = runCatching { UUID.fromString(raw) }.getOrNull()
    return id?.takeIf { it.toString().equals(raw, ignoreCase = true) }
}

internal fun canCancelModelDownload(info: WorkInfo?): Boolean =
    info?.run { ModelDownloadWorkPolicy.WORK_TAG in tags && !state.isFinished } ?: false

class ModelDownloadCancelActivity : ComponentActivity() {
    private enum class DialogState { LOOKING_UP, READY, CLOSING }
    private var state by mutableStateOf(DialogState.LOOKING_UP)

    override fun attachBaseContext(newBase: Context) = super.attachBaseContext(AppLocalePrefs.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val workId = modelDownloadNotificationId(intent.data?.lastPathSegment) ?: return closeHost()
        val manager = WorkManager.getInstance(applicationContext)
        val work = manager.getWorkInfoByIdFlow(workId)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                work.collect { info ->
                    if (state != DialogState.CLOSING) {
                        if (canCancelModelDownload(info)) state = DialogState.READY else closeHost()
                    }
                }
            }
        }
        setContent {
            ClickTranslateTheme(themeMode = ThemeModePrefs.read(this)) {
                if (state == DialogState.READY) {
                    ModelDownloadCancelDialog(onDismiss = ::closeHost, onConfirm = {
                        if (state == DialogState.READY) {
                            state = DialogState.CLOSING
                            lifecycleScope.launch {
                                try {
                                    if (canCancelModelDownload(work.first())) manager.cancelWorkById(workId)
                                } finally {
                                    closeHost()
                                }
                            }
                        }
                    })
                }
            }
        }
    }

    private fun closeHost() {
        state = DialogState.CLOSING
        if (isFinishing) return
        if (isTaskRoot) finishAndRemoveTask() else finish()
    }

    companion object {
        fun pendingIntent(context: Context, workId: UUID): PendingIntent {
            val request = Intent(context, ModelDownloadCancelActivity::class.java)
                .setData(Uri.parse("clicktranslate-model-download://cancel/$workId"))
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION)
            val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
            return PendingIntent.getActivity(context, 0, request, flags)
        }
    }
}
