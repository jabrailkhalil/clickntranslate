package dev.clickn.translate.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.translate.MlKitDownloadPhase
import dev.clickn.translate.translate.MlKitModelDownloadSession
import dev.clickn.translate.translate.MlKitModelDownloadState

@Composable
internal fun rememberMlKitModelDownloadSession(download: suspend (Pair<String, String>) -> Unit): MlKitModelDownloadSession {
    val currentDownload by rememberUpdatedState(download)
    val scope = rememberCoroutineScope()
    val session = remember(scope) { MlKitModelDownloadSession(scope) { pair -> currentDownload(pair) } }
    DisposableEffect(session) { onDispose { session.reset() } }
    return session
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun MlKitModelDownloadActions(
    running: Boolean,
    downloadLabel: String,
    onDownload: () -> Unit,
    onCancel: () -> Unit,
    requestId: Long,
    downloadEnabled: Boolean = true,
    trailingAction: @Composable () -> Unit = {},
) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onDownload, enabled = !running && downloadEnabled, modifier = Modifier.weight(1f, fill = false)) {
                Text(downloadLabel)
            }
            if (running) {
                ModelDownloadCancelButton(requestKey = requestId.toString(), onCancel = onCancel)
            }
        }
        trailingAction()
    }
}

@Composable
internal fun MlKitSourceModelDeleteButton(
    pair: Pair<String, String>,
    sourceLanguageName: String,
    enabled: Boolean,
    onDelete: (Pair<String, String>) -> Unit,
) {
    var showConfirm by remember(pair) { mutableStateOf(false) }
    OutlinedButton(onClick = { showConfirm = true }, enabled = enabled) {
        Text(stringResource(R.string.settings_model_delete_confirm_yes))
    }
    if (showConfirm) {
        CatalystAlertDialog(
            onDismissRequest = { showConfirm = false },
            title = { Text(stringResource(R.string.settings_model_delete_confirm_title)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(sourceLanguageName)
                    Text(stringResource(R.string.settings_model_delete_confirm_message))
                }
            },
            dismissButton = {
                TextButton(onClick = { showConfirm = false }) { Text(stringResource(R.string.settings_model_delete_confirm_no)) }
            },
            confirmButton = {
                DestructiveTextButton(
                    label = stringResource(R.string.settings_model_delete_confirm_yes),
                    onClick = {
                            showConfirm = false
                            onDelete(pair)
                    },
                )
            },
        )
    }
}

@Composable
internal fun MlKitModelDownloadFeedback(state: MlKitModelDownloadState) {
    val message = when (state.phase) {
        MlKitDownloadPhase.IDLE -> return
        MlKitDownloadPhase.READY -> stringResource(R.string.settings_mlkit_model_ready)
        MlKitDownloadPhase.CANCELLED -> stringResource(R.string.settings_mlkit_model_waiting_stopped)
        MlKitDownloadPhase.DOWNLOADING -> stringResource(R.string.settings_mlkit_model_downloading)
        MlKitDownloadPhase.TIMED_OUT -> stringResource(R.string.settings_mlkit_download_timeout_help)
        MlKitDownloadPhase.FAILED -> stringResource(R.string.settings_mlkit_model_download_failed, state.error.orEmpty())
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        val color = when (state.phase) {
            MlKitDownloadPhase.FAILED, MlKitDownloadPhase.TIMED_OUT -> MaterialTheme.colorScheme.error
            else -> MaterialTheme.colorScheme.onSurfaceVariant
        }
        Text(message, style = MaterialTheme.typography.bodySmall, color = color)
        state.browserUrl?.let { url ->
            ExternalBrowserLinkButton(url = url, actionLabel = stringResource(R.string.settings_mlkit_download_open_browser))
        }
    }
}
