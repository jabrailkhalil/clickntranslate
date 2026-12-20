package dev.clickn.translate.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.OcrEngineCatalog
import dev.clickn.translate.data.OcrEngineKind

internal fun autoOcrRouteLabelRes(route: AutoOcrRoute?): Int = when (route?.engine) {
    null -> R.string.settings_translation_preset_import_none
    OcrEngineKind.PADDLE_ONNX -> route.paddleVersion.displayNameRes
    else -> OcrEngineCatalog.option(route.engine).labelRes
}

@Composable
internal fun autoOcrRouteLabel(route: AutoOcrRoute?): String = stringResource(autoOcrRouteLabelRes(route))

@Composable
internal fun AutoOcrEngineSheet(
    title: String,
    current: AutoOcrRoute?,
    options: List<AutoOcrRoute?>,
    state: (AutoOcrRoute?) -> AutoOcrOptionState,
    canSelect: (AutoOcrRoute?, AutoOcrOptionState) -> Boolean,
    downloadBusy: Boolean,
    onSelect: (AutoOcrRoute?) -> Unit,
    onDownload: (AutoOcrRoute) -> Unit,
    onDismiss: () -> Unit,
) {
    val grouped = remember(options) { options.groupBy(::autoOcrOptionGroup) }
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = MaterialTheme.colorScheme.surface,
    ) {
        SheetSystemBars()
        Column(Modifier.fillMaxWidth().heightIn(max = 600.dp).padding(horizontal = 16.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
                IconButton(onClick = onDismiss) { Icon(Icons.Default.Close, stringResource(R.string.common_close)) }
            }
            LazyColumn(modifier = Modifier.selectableGroup(), contentPadding = PaddingValues(bottom = 16.dp)) {
                var first = true
                AutoOcrOptionGroup.entries.forEach { group ->
                    val routes = grouped[group].orEmpty()
                    if (routes.isNotEmpty()) {
                        if (!first) item { HorizontalDivider(Modifier.padding(top = 8.dp)) }
                        first = false
                        item {
                            val label = when (group) {
                                AutoOcrOptionGroup.ON_DEVICE -> R.string.settings_auto_ocr_group_on_device
                                AutoOcrOptionGroup.LOCAL -> R.string.settings_auto_ocr_group_local
                                AutoOcrOptionGroup.CLOUD -> R.string.settings_auto_ocr_group_cloud
                            }
                            Text(
                                text = stringResource(label),
                                modifier = Modifier.padding(start = 8.dp, top = 12.dp, bottom = 4.dp),
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        items(routes) { route ->
                            val optionState = state(route)
                            val selectable = canSelect(route, optionState)
                            RouteOptionRow(route, current == route, selectable, optionState, downloadBusy, onSelect, onDownload)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun RouteOptionRow(
    route: AutoOcrRoute?,
    selected: Boolean,
    selectable: Boolean,
    optionState: AutoOcrOptionState,
    downloadBusy: Boolean,
    onSelect: (AutoOcrRoute?) -> Unit,
    onDownload: (AutoOcrRoute) -> Unit,
) {
    val palette = MaterialTheme.colorScheme
    val background = if (selected) palette.surfaceContainerHighest else Color.Transparent
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(background),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            Modifier.weight(1f).heightIn(min = 48.dp)
                .selectable(selected = selected, enabled = selectable, role = Role.RadioButton) { onSelect(route) }
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RadioButton(selected = selected, enabled = selectable, onClick = null)
            Spacer(Modifier.width(12.dp))
            Text(
                text = stringResource(autoOcrRouteLabelRes(route)),
                modifier = Modifier.weight(1f),
                style = MaterialTheme.typography.bodyMedium,
                color = palette.onSurface.copy(alpha = if (selectable) 1f else 0.38f),
            )
        }
        when (optionState) {
            AutoOcrOptionState.READY -> Unit
            AutoOcrOptionState.DOWNLOAD -> TextButton(
                enabled = !downloadBusy,
                onClick = { route?.let(onDownload) },
            ) { Text(stringResource(R.string.settings_mlkit_model_download_short)) }
            AutoOcrOptionState.UNSUPPORTED, AutoOcrOptionState.UNCONFIGURED -> Text(
                text = stringResource(
                    if (optionState == AutoOcrOptionState.UNSUPPORTED) R.string.settings_auto_ocr_unsupported
                    else R.string.settings_auto_ocr_unconfigured,
                ),
                modifier = Modifier.padding(horizontal = 8.dp),
                style = MaterialTheme.typography.bodySmall,
                color = palette.onSurfaceVariant,
            )
            AutoOcrOptionState.CHECKING, AutoOcrOptionState.DOWNLOADING -> CircularProgressIndicator(
                modifier = Modifier.padding(horizontal = 12.dp).size(18.dp),
                strokeWidth = 2.dp,
            )
        }
    }
}
