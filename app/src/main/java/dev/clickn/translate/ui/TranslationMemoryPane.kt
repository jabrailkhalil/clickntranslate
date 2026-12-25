package dev.clickn.translate.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.clickn.translate.R
import dev.clickn.translate.data.Languages
import dev.clickn.translate.translate.TranslationMemoryEntity
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.launch

internal class LibraryEntryWrite {
    var running by mutableStateOf(false)
        private set
    var failed by mutableStateOf(false)
        private set

    suspend fun submit(change: suspend () -> Boolean): Boolean {
        if (running) return false
        running = true
        failed = false
        return try {
            val saved = change()
            failed = !saved
            saved
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            timber.log.Timber.w(error, "Library entry change failed")
            failed = true
            false
        } finally {
            running = false
        }
    }
}

private enum class MemoryAction { EDIT, DELETE }

@Composable
internal fun TranslationMemoryPane(
    entries: List<TranslationMemoryEntity>,
    query: String,
    onUpdate: suspend (id: Long, correctedSource: String, correctedTranslation: String) -> Boolean,
    onDelete: suspend (id: Long) -> Unit,
    masterSwitch: @Composable () -> Unit = {},
) {
    val results = remember(entries, query) { TranslationMemoryListFilterPolicy.filter(entries, query) }
    var selectedId by rememberSaveable { mutableStateOf<Long?>(null) }
    var action by rememberSaveable { mutableStateOf(MemoryAction.EDIT) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item(key = "memory-master") { masterSwitch() }
        if (results.isEmpty()) {
            item {
                Text(
                    text = stringResource(
                        if (entries.isEmpty()) R.string.translation_memory_empty
                        else R.string.translation_memory_filter_empty,
                    ),
                    modifier = Modifier.fillMaxWidth().padding(24.dp),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        items(results, key = { it.id }) { entry ->
            TranslationMemoryCard(entry) { next ->
                action = next
                selectedId = entry.id
            }
        }
    }

    val selected = selectedId?.let { id -> entries.firstOrNull { it.id == id } } ?: return
    val write = remember(selected.id, action) { LibraryEntryWrite() }
    val scope = rememberCoroutineScope()
    val dismiss = { if (!write.running) selectedId = null }
    fun save(change: suspend () -> Boolean) {
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            if (selectedId == selected.id && write.submit(change)) selectedId = null
        }
    }
    when (action) {
        MemoryAction.EDIT -> TranslationMemoryEditor(selected, write, dismiss) { source, translation ->
            save { onUpdate(selected.id, source, translation) }
        }
        MemoryAction.DELETE -> TranslationMemoryDeleteDialog(selected, write, dismiss) {
            save {
                onDelete(selected.id)
                true
            }
        }
    }
}

@Composable
private fun TranslationMemoryCard(entry: TranslationMemoryEntity, onAction: (MemoryAction) -> Unit) {
    val palette = MaterialTheme.colorScheme
    val type = MaterialTheme.typography
    val context = LocalContext.current
    val sourceLanguage = Languages.nameOf(context, entry.sourceLang)
    val targetLanguage = Languages.nameOf(context, entry.targetLang)
    val appLabel = if (entry.scopePackage.isBlank()) {
        stringResource(R.string.glossary_scope_global)
    } else {
        entry.appLabel.ifBlank { entry.scopePackage }
    }
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        color = palette.surface,
        border = BorderStroke(1.dp, palette.outlineVariant),
    ) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(text = entry.correctedSource, style = type.bodyLarge)
                Text(text = entry.correctedTranslation, style = type.bodyMedium, color = palette.primary)
                if (entry.observedSource != entry.correctedSource && entry.observedSource.isNotBlank()) {
                    Text(
                        text = stringResource(R.string.translation_memory_observed_source_format, entry.observedSource),
                        style = type.bodySmall,
                        color = palette.onSurfaceVariant,
                    )
                }
                Text(text = appLabel, style = type.bodySmall, color = palette.onSurfaceVariant)
                Text(text = "$sourceLanguage -> $targetLanguage", style = type.bodySmall, color = palette.onSurfaceVariant)
            }
            IconButton(onClick = { onAction(MemoryAction.EDIT) }) {
                Icon(Icons.Default.Edit, stringResource(R.string.translation_memory_edit))
            }
            IconButton(onClick = { onAction(MemoryAction.DELETE) }) {
                Icon(Icons.Default.Delete, stringResource(R.string.translation_memory_delete))
            }
        }
    }
}

@Composable
private fun TranslationMemoryEditor(
    entry: TranslationMemoryEntity,
    write: LibraryEntryWrite,
    onDismiss: () -> Unit,
    onSave: (String, String) -> Unit,
) {
    val palette = MaterialTheme.colorScheme
    val type = MaterialTheme.typography
    val cancel = stringResource(android.R.string.cancel)
    var source by rememberSaveable(entry.id) { mutableStateOf(entry.correctedSource) }
    var translation by rememberSaveable(entry.id) { mutableStateOf(entry.correctedTranslation) }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val focus = LocalFocusManager.current
        val keyboard = LocalSoftwareKeyboardController.current
        MemoryDialogSurface(
            modifier = Modifier.safeDrawingPadding().padding(16.dp).widthIn(max = 560.dp).fillMaxWidth(),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(stringResource(R.string.translation_memory_edit), Modifier.weight(1f), style = type.titleLarge)
                IconButton(onClick = onDismiss) { Icon(Icons.Default.Close, cancel) }
            }
            HorizontalDivider()
            Column(
                Modifier.weight(1f, fill = false).fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(stringResource(R.string.translation_memory_observed_source), style = type.titleSmall)
                Text(entry.observedSource, style = type.bodyMedium, color = palette.onSurfaceVariant)
                OutlinedTextField(
                    readOnly = write.running,
                    value = source,
                    onValueChange = { source = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text(stringResource(R.string.translation_memory_corrected_source)) },
                    minLines = 2,
                )
                OutlinedTextField(
                    readOnly = write.running,
                    value = translation,
                    onValueChange = { translation = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text(stringResource(R.string.translation_memory_corrected_translation)) },
                    minLines = 2,
                )
            }
            if (write.failed) {
                Text(stringResource(R.string.library_write_failed), Modifier.padding(horizontal = 20.dp),
                    color = MaterialTheme.colorScheme.error)
            }
            MemoryDialogActions(onDismiss) {
                Button(
                    onClick = {
                        focus.clearFocus()
                        keyboard?.hide()
                        onSave(source.trim(), translation.trim())
                    },
                    enabled = !write.running && source.isNotBlank() && translation.isNotBlank(),
                ) { Text(stringResource(R.string.translation_memory_save)) }
            }
        }
    }
}

@Composable
private fun TranslationMemoryDeleteDialog(
    entry: TranslationMemoryEntity,
    write: LibraryEntryWrite,
    onDismiss: () -> Unit,
    onConfirm: () -> Unit,
) {
    Dialog(onDismissRequest = onDismiss) {
        MemoryDialogSurface(Modifier.widthIn(max = 320.dp).fillMaxWidth()) {
            Text(
                text = stringResource(R.string.translation_memory_delete_confirm_title),
                modifier = Modifier.padding(horizontal = 20.dp, vertical = 16.dp),
                style = MaterialTheme.typography.titleLarge,
            )
            HorizontalDivider()
            Text(
                text = stringResource(
                    R.string.translation_memory_delete_confirm_message, entry.correctedSource, entry.correctedTranslation,
                ),
                modifier = Modifier.weight(1f, fill = false).padding(20.dp).verticalScroll(rememberScrollState()),
                style = MaterialTheme.typography.bodyMedium,
            )
            if (write.failed) {
                Text(stringResource(R.string.library_write_failed), Modifier.padding(horizontal = 20.dp),
                    color = MaterialTheme.colorScheme.error)
            }
            MemoryDialogActions(onDismiss) {
                DestructiveTextButton(stringResource(R.string.translation_memory_delete), onConfirm, enabled = !write.running)
            }
        }
    }
}

@Composable
private fun MemoryDialogSurface(modifier: Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(8.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        shadowElevation = 8.dp,
    ) {
        Column(content = content)
    }
}

@Composable
private fun MemoryDialogActions(onDismiss: () -> Unit, confirm: @Composable () -> Unit) {
    HorizontalDivider()
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.End,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TextButton(onClick = onDismiss) { Text(stringResource(android.R.string.cancel)) }
        confirm()
    }
}
