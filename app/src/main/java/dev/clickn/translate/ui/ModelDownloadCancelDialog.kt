package dev.clickn.translate.ui

import androidx.annotation.StringRes
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.Saver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.res.stringResource
import dev.clickn.translate.R
import dev.clickn.translate.download.ModelDownloadCancelConfirmation

private fun confirmationSaver(owner: String) = Saver<ModelDownloadCancelConfirmation, String>(
    save = { state -> state.request.value },
    restore = { stored ->
        stored.takeIf(owner::equals)?.let {
            ModelDownloadCancelConfirmation().apply { show(it) }
        }
    },
)

@Composable
internal fun ModelDownloadCancelButton(requestKey: String, onCancel: () -> Unit) {
    val currentKey = rememberUpdatedState(requestKey)
    val confirmation = rememberSaveable(requestKey, saver = confirmationSaver(requestKey)) {
        ModelDownloadCancelConfirmation()
    }
    DownloadDialogAction(R.string.model_download_cancel) { confirmation.show(requestKey) }
    if (confirmation.request.collectAsState().value != requestKey) return

    ModelDownloadCancelDialog(onDismiss = confirmation::dismiss) {
        if (confirmation.consume(currentKey.value)) onCancel()
    }
}

@Composable
private fun DownloadDialogAction(@StringRes label: Int, activate: () -> Unit) {
    TextButton(onClick = activate) { Text(text = stringResource(label)) }
}

@Composable
internal fun ModelDownloadCancelDialog(onDismiss: () -> Unit, onConfirm: () -> Unit) {
    CatalystAlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(text = stringResource(R.string.model_download_cancel_confirm_title)) },
        confirmButton = { DownloadDialogAction(R.string.model_download_cancel_confirm_ok, onConfirm) },
        dismissButton = { DownloadDialogAction(R.string.model_download_cancel, onDismiss) },
    )
}
